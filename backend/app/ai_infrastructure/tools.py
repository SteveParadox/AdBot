"""Controlled MCP client inside native workspace and tool authorization.

Discovery never registers or authorizes a tool. Only operator-pinned read-only
schemas can execute. External descriptions, prompts and responses remain data.
"""
import asyncio
import json
import os
import re
import sys
from contextlib import AsyncExitStack
from pathlib import Path
import httpx
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaValidationError
from ..concurrency import database_call
from ..config import settings
from ..egress import egress_proxy
from ..privacy import register_secrets
from ..research.policy import PublicPolicy
from .contracts import AuthorizationDenied, UnsupportedCapability
from .governance import authorize, digest, log_event, reserve_async, settle

VERSION, MAX_MESSAGE = '2025-11-25', 1000000
NATIVE_TOOLS = [
    {'name': 'native/document_retrieval', 'version': 1, 'capability': 'documents:read', 'status': 'active', 'read_only': True},
    {'name': 'native/browser', 'version': 1, 'capability': 'browser:authorized_actions', 'status': 'native_controller_only', 'read_only': False},
    {'name': 'native/research', 'version': 1, 'capability': 'research:read', 'status': 'native_research_api_only', 'read_only': True}]


def validate_schema(schema):
    if not isinstance(schema, dict) or schema.get('type') != 'object' or len(json.dumps(schema, allow_nan=False)) > 32000:
        raise ValueError('MCP schema must be a bounded object')
    def walk(node, depth=0):
        if depth > 12:
            raise ValueError('MCP schema nesting exceeds limit')
        if isinstance(node, dict):
            if any(key in node for key in ('$ref', '$dynamicRef', '$recursiveRef', '$id')):
                raise ValueError('MCP schema references are forbidden')
            if any(key in node for key in ('pattern', 'patternProperties')):
                raise UnsupportedCapability('Regex schemas require a separately bounded validator')
            for value in node.values():
                walk(value, depth+1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth+1)
    walk(schema)
    Draft202012Validator.check_schema(schema)
    return schema


def configuration(name):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,60}', name):
        raise ValueError('Invalid MCP connection ID')
    config = settings().ai_mcp_servers.get(name)
    if not config or config.get('approved') is not True:
        raise AuthorizationDenied('MCP connection is not operator-approved')
    if config.get('transport') not in {'stdio', 'http'}:
        raise UnsupportedCapability('Unsupported MCP transport')
    return config


def tool_registry():
    result = list(NATIVE_TOOLS)
    for server, config in settings().ai_mcp_servers.items():
        if config.get('approved') is not True:
            continue
        for name, tool in config.get('tools', {}).items():
            result.append({'name': f'mcp/{server}/{name}', 'version': tool.get('version', 1),
                'capability': 'tools:read', 'read_only': tool.get('read_only') is True,
                'schema_hash': digest(validate_schema(tool['schema'])), 'status': 'approved'})
    return result


class MCPClient:
    def __init__(self, name):
        self.name, self.config = name, configuration(name)
        self.stack = AsyncExitStack()
        self.process = self.client = None
        self.session_id = None
        self.sequence = 0
        self.lock = asyncio.Lock()
        self.capabilities = {}
        self.timeout = min(20, max(1, self.config.get('timeout_seconds', 10)))

    async def __aenter__(self):
        await self.stack.__aenter__()
        try:
            if self.config['transport'] == 'stdio':
                argv = self.config.get('argv', [])
                if (not argv or len(argv) > 20 or not Path(argv[0]).is_absolute()
                        or not all(isinstance(a, str) and '\x00' not in a and len(a) < 4000 for a in argv)):
                    raise ValueError('Stdio requires an operator-approved absolute executable and fixed argv')
                env = {k: v for k, v in os.environ.items() if k.upper() in {'PATH', 'SYSTEMROOT', 'LANG', 'LC_ALL', 'TMPDIR'}}
                env.update(self.config.get('environment', {}))
                register_secrets(list(self.config.get('environment', {}).values()))
                self.process = await asyncio.create_subprocess_exec(*argv, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=env,
                    limit=MAX_MESSAGE+1, start_new_session=sys.platform != 'win32')
            else:
                policy = PublicPolicy()
                if not policy.check(self.config['url']).startswith('https://'):
                    raise ValueError('Remote MCP requires HTTPS')
                proxy = await self.stack.enter_async_context(egress_proxy(policy, service='research'))
                self.client = await self.stack.enter_async_context(httpx.AsyncClient(proxy=proxy, trust_env=False,
                    follow_redirects=False, timeout=self.timeout))
            result = await self.rpc('initialize', {'protocolVersion': VERSION, 'capabilities': {},
                'clientInfo': {'name': 'AdBot', 'version': '1'}})
            if result.get('protocolVersion') != VERSION:
                raise UnsupportedCapability('MCP protocol revision was not negotiated')
            if not isinstance(result.get('capabilities', {}), dict):
                raise ValueError('Invalid MCP capabilities')
            self.capabilities = result.get('capabilities', {})
            await self.notify('notifications/initialized', {})
            return self
        except BaseException:
            await self.__aexit__(*sys.exc_info())
            raise

    async def __aexit__(self, *exc):
        if self.process:
            if self.process.returncode is None:
                try:
                    if sys.platform != 'win32':
                        import signal
                        os.killpg(self.process.pid, signal.SIGKILL)
                    else:
                        self.process.kill()
                except ProcessLookupError:
                    pass
            while await self.process.stdout.read(65536):
                pass
            await self.process.wait()
        if self.client and self.session_id:
            try:
                await asyncio.wait_for(self.client.delete(self.config['url'], headers=self.headers()), 2)
            except Exception:
                pass
        await self.stack.__aexit__(*exc)

    def headers(self):
        headers = {'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': VERSION}
        if self.session_id:
            headers['Mcp-Session-Id'] = self.session_id
        credential = self.config.get('bearer_token', '')
        if credential:
            register_secrets([credential])
            headers['Authorization'] = 'Bearer '+credential
        return headers

    async def exchange(self, message, notification=False):
        raw = json.dumps(message, separators=(',', ':'), allow_nan=False).encode()
        if len(raw) > MAX_MESSAGE:
            raise ValueError('MCP request exceeds limit')
        async with asyncio.timeout(self.timeout):
            if self.process:
                self.process.stdin.write(raw+b'\n')
                await self.process.stdin.drain()
                if notification:
                    return None
                for _ in range(64):
                    line = await self.process.stdout.readline()
                    if not line or len(line) > MAX_MESSAGE:
                        raise ValueError('Invalid MCP stdio response')
                    value = json.loads(line)
                    if not isinstance(value, dict):
                        raise ValueError('Invalid MCP envelope')
                    if value.get('id') == message['id']:
                        return value
                    if 'method' in value and 'id' in value:
                        self.process.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': value['id'],
                            'error': {'code': -32601, 'message': 'Client capability not supported'}}).encode()+b'\n')
                        await self.process.stdin.drain()
                raise ValueError('MCP notification limit exceeded')
            async with self.client.stream('POST', self.config['url'], json=message, headers=self.headers()) as response:
                response.raise_for_status()
                session = response.headers.get('mcp-session-id')
                if session:
                    if len(session) > 200 or not all(33 <= ord(c) <= 126 for c in session):
                        raise ValueError('Invalid MCP session ID')
                    if self.session_id and self.session_id != session:
                        raise ValueError('MCP session changed unexpectedly')
                    self.session_id = session
                data, buffer, messages = bytearray(), bytearray(), 0
                sse = response.headers.get('content-type', '').startswith('text/event-stream')
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_MESSAGE:
                        raise ValueError('MCP response exceeds limit')
                    if sse:
                        buffer.extend(chunk)
                        normalized = bytes(buffer).replace(b'\r\n', b'\n')
                        while b'\n\n' in normalized:
                            block, normalized = normalized.split(b'\n\n', 1)
                            payload = b'\n'.join(line[5:].strip() for line in block.splitlines() if line.startswith(b'data:'))
                            if not payload:
                                continue
                            messages += 1
                            if messages > 64:
                                raise ValueError('MCP SSE message limit exceeded')
                            value = json.loads(payload)
                            if not isinstance(value, dict):
                                raise ValueError('Invalid MCP SSE envelope')
                            if 'method' in value and 'id' in value:
                                raise UnsupportedCapability('Remote client sampling and elicitation are unsupported')
                            if value.get('id') == message.get('id') and ('result' in value or 'error' in value):
                                return value
                        buffer = bytearray(normalized)
                if notification:
                    return None
                if not response.headers.get('content-type', '').startswith('application/json'):
                    raise ValueError('MCP stream ended without a matching response')
                return json.loads(data)

    async def rpc(self, method, params):
        async with self.lock:
            self.sequence += 1
            identifier = self.sequence
            try:
                value = await self.exchange({'jsonrpc': '2.0', 'id': identifier, 'method': method, 'params': params})
            except (asyncio.CancelledError, TimeoutError):
                try:
                    await asyncio.wait_for(self.notify('notifications/cancelled',
                        {'requestId': identifier, 'reason': 'Operation cancelled'}), .5)
                except BaseException:
                    pass
                raise
            if (not isinstance(value, dict) or value.get('jsonrpc') != '2.0' or value.get('id') != identifier
                    or 'error' in value or not isinstance(value.get('result'), dict)):
                raise ValueError('MCP request failed or returned an invalid response')
            return value['result']

    async def notify(self, method, params):
        await self.exchange({'jsonrpc': '2.0', 'method': method, 'params': params}, True)

    async def discover(self):
        result = {}
        for capability, method, field in [('tools', 'tools/list', 'tools'), ('resources', 'resources/list', 'resources'),
                                           ('prompts', 'prompts/list', 'prompts')]:
            if capability not in self.capabilities:
                result[field] = []
                continue
            rows, cursor = [], None
            for _ in range(5):
                page = await self.rpc(method, {'cursor': cursor} if cursor else {})
                items = page.get(field, [])
                if not isinstance(items, list) or len(items) > 100:
                    raise ValueError('MCP discovery exceeds limits')
                rows.extend(items)
                cursor = page.get('nextCursor')
                if not cursor:
                    break
            result[field], result[field+'_truncated'] = rows, bool(cursor)
        for tool in result['tools']:
            validate_schema(tool['inputSchema'])
        return {'protocol_version': VERSION, 'trust': 'untrusted_server_metadata', **result}


async def invoke(identity, server, tool, arguments):
    name = f'mcp/{server}/{tool}'
    _, policy = await database_call(authorize, identity)
    if name not in policy.allowed_tools or name in policy.denied_tools:
        raise AuthorizationDenied('Tool capability not granted to workspace')
    approved = configuration(server).get('tools', {}).get(tool)
    if not approved or approved.get('read_only') is not True:
        raise AuthorizationDenied('Only explicitly approved read-only MCP tools can be invoked')
    schema = validate_schema(approved['schema'])
    if len(json.dumps(arguments)) > 64000:
        raise ValueError('Tool arguments exceed limit')
    try:
        Draft202012Validator(schema).validate(arguments)
    except SchemaValidationError:
        raise ValueError('Tool arguments do not match the approved schema') from None
    receipt = await reserve_async(identity, {'tool_calls': 1})
    dispatched = False
    try:
        async with MCPClient(server) as client:
            if 'tools' not in client.capabilities:
                raise UnsupportedCapability('MCP server does not expose tools')
            discovered = await client.rpc('tools/list', {})
            found = next((t for t in discovered.get('tools', []) if t.get('name') == tool), None)
            if not found or digest(validate_schema(found['inputSchema'])) != digest(schema):
                raise AuthorizationDenied('Discovered schema differs from operator-approved version')
            _, current = await database_call(authorize, identity)
            if name not in current.allowed_tools or name in current.denied_tools:
                raise AuthorizationDenied('Tool permission revoked before dispatch')
            dispatched = True
            result = await client.rpc('tools/call', {'name': tool, 'arguments': arguments})
            _, final = await database_call(authorize, identity)
            if name not in final.allowed_tools or name in final.denied_tools:
                raise AuthorizationDenied('Tool permission revoked during execution')
            from .policy import protect_tool_output
            protect_tool_output(result)
            await database_call(log_event, identity, 'tool', 'failure' if result.get('isError') else 'success', requests=1)
            await database_call(settle, identity, receipt, {'tool_calls': 1})
            return {'trust': 'untrusted_tool_result', 'tool': name, 'version': approved.get('version', 1), 'result': result}
    finally:
        await database_call(settle, identity, receipt, None, dispatched=dispatched)
