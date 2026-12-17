"""Read-only inventory, projected evidence and healthy assisted-input boundaries."""
import json
from types import SimpleNamespace

import pytest

from app.agent import semantic_observer
from app.agent.collection_state import filtered_url, sensitive_url
from app.agent.directory import READ_DIRECTORY, DirectoryCollection, directory_result
from app.agent.structure import READ_STRUCTURE
from test_accessibility import decision
from test_collection_observation import ENTITY, TABLE, URL, cards, catalog_page  # noqa: F401
from test_directory_strategy import Policy, observation, row as make_row


@pytest.mark.parametrize("selector", [
    "?flag", "?condition=", "?cursor=west", "?page=blue", "?offset=-1", "?page=2&page=4",
    "#active", "#?flag", "#/results?color=green", "?page=2&segment", "?offset=1;area=blue",
])
def test_unverified_url_selectors_do_not_establish_an_entire_collection(selector):
    assert filtered_url(URL + selector)


@pytest.mark.parametrize("selector", ["", "?page=1", "?p=2", "?offset=0", "?offset=250", "#?page=2"])
def test_plain_numeric_paging_is_preserved(selector):
    assert not filtered_url(URL + selector)


@pytest.mark.parametrize("field", ["passcode", "OTP", "one-time-code", "one_time_code", "pin"])
def test_one_time_credentials_stay_out_of_public_urls_and_prose(field):
    for prefix in ("?", "#/send?"):
        location = URL + prefix + field + "=MARK_PRIVATE"
        assert sensitive_url(location)
        assert "MARK_" not in semantic_observer.redact(f"{location} {field}=MARK_PRIVATE")
    public = URL + "?spin=clockwise&pinpoint=north&opinion=neutral"
    assert not sensitive_url(public) and semantic_observer.redact(public) == public


@pytest.mark.parametrize("selector,expected", [
    ("?page=2&region=north", 1), ("?region=south&page=2", 0), ("?page=2", 0),
    ("?region=north&page=blue", 0), ("?region=north&page=2&page=3", 0),
])
def test_partial_collection_can_detect_cycles_without_mixing_filtered_views(selector, expected):
    state = {}
    collection = DirectoryCollection("semantic:tools", state)
    stock = observation([make_row("Meter", "Tools")], total=2, forward=1)
    base = stock["url"]
    stock["url"] += "?region=north"
    stock["elements"] = [{"role": "link", "name": "Next", "href": base + selector,
                          "visible": True, "actionable": True}]
    action, reason = collection.advance(stock, 1, Policy())
    assert action and action.url == base + selector and not reason
    stock.update(url=action.url, elements=[])
    _, reason = collection.advance(stock, 2, Policy())
    assert state.get("repeated_pages", 0) == expected
    assert state["filtered"] and directory_result(state, reason)["partial"]


@pytest.mark.parametrize("generation", [None, "directory-v2"])
def test_obsolete_directory_sources_require_reobservation_and_retain_charges(generation):
    state = {"classification_calls": 3, "offline_semantics": {"pairs": 16, "reserved_pairs": 5}}
    inventory = DirectoryCollection(ENTITY, state)
    fixture = observation([make_row("Elm", "Torque wrench")])
    inventory.advance(fixture, 1, Policy())
    assert directory_result(state)["verification"]["complete"]
    fresh = json.loads(json.dumps(state))
    DirectoryCollection(ENTITY, fresh)
    assert directory_result(fresh)["verification"]["complete"]
    if generation:
        state["source_generation"] = generation
    else:
        state.pop("source_generation", None)
    # Re-signing an old observation cannot turn it into current evidence.
    from app.agent.directory import _observation_digest
    state["observation_digest"] = _observation_digest(state)
    stale = directory_result(state)
    assert stale["partial"] and not stale["claims"] and not stale["evidence"]
    action, reason = inventory.advance(fixture, 2, Policy())
    assert action is None and reason
    resumed = DirectoryCollection(ENTITY, state)
    assert not state["records"] and not state["pages"] and not state["totals"]
    assert not state.get("terminal") and not state.get("observation_digest")
    assert state["classification_calls"] == 3 and state["offline_semantics"] == fresh["offline_semantics"]
    resumed.advance(fixture, 3, Policy())
    assert directory_result(state)["verification"]["complete"]
    assert {item["step_id"] for item in directory_result(state)["evidence"]} == {3}


def test_obsolete_partial_navigation_does_not_suppress_fresh_discovery():
    state = {}
    DirectoryCollection(ENTITY, state)
    state.update(source_generation="directory-v2", attempted=[URL], loading_checks=2, classification_calls=4)
    DirectoryCollection(ENTITY, state)
    assert not state["attempted"] and not state.get("loading_checks")
    assert state["classification_calls"] == 4


def markup(extra="", *, more=""):
    return f"<style></style><main><h1>Products</h1>{extra}<p>2 items</p>{cards(more)}{TABLE}</main>"


@pytest.mark.browser
async def test_active_facets_share_one_conservative_rule_without_consuming_sort_or_layout(catalog_page):  # noqa: F811
    active = [
        '<select name=category><option>All categories</option><option selected>All premium bundles</option></select>',
        '<button aria-pressed=true>Discounted only</button>',
        '<label><input type=checkbox checked>Open only</label>',
        '<label><input type=radio name=area>All</label><label><input type=radio name=area checked>West</label>',
        '<div role=tablist><button role=tab>All</button><button role=tab aria-selected=true>All premium</button></div>',
        '<select id=condition><option>Used</option><option>New</option></select>',
        '<input name=location value=West>',
        '<aside hidden><label><input name=filter type=checkbox checked>Green</label></aside>',
        '<details><summary>Refine</summary><input type=radio checked></details>',
    ]
    neutral = [
        '<select name=category><option selected>All categories</option><option>Used</option></select>',
        '<select name=sort><option>Latest</option><option>Earliest</option></select>',
        '<button aria-pressed=true>Grid view</button>',
        '<input type=search hidden value=unused>',
        '<label><input type=checkbox checked>Subscribe</label>',
        '<input type=search name=keywords value=" ">',
    ]
    failures = []
    for control in active + neutral:
        await catalog_page.set_content(markup(control))
        flags = [(await catalog_page.evaluate(READ_DIRECTORY, {"table": table}))["filtered"]
                 for table in (False, True)]
        groups = await catalog_page.evaluate(READ_STRUCTURE, {"nodes": 1000, "rows": 40})
        assert groups
        flags.extend(group["filtered"] for group in groups)
        if not all(value == (control in active) for value in flags):
            failures.append(control)
    assert not failures


@pytest.mark.browser
async def test_cssom_opacity_changes_invalidate_both_read_caches(catalog_page, monkeypatch):  # noqa: F811
    monkeypatch.setattr(semantic_observer, "time", SimpleNamespace(
        monotonic=lambda: 1, perf_counter=semantic_observer.time.perf_counter))
    page, observer = catalog_page, semantic_observer.Observer()
    claim = "A calibrated instrument for measuring forces under controlled conditions."

    async def scan():
        return await observer.observe(page, "t1", goal="Calibrated instruments", directory=ENTITY, research=True)

    for css in ("article {opacity:0}", "article p {opacity:0}", "article p span {opacity:0}"):
        await page.set_content(markup(more=f"<p><span>{claim}</span></p>"))
        first = await scan()
        assert first["directory"]["rows"] and claim in str(first["research_chunks"])
        cached = await scan()
        assert cached["observation_metrics"]["collection_cache_hit"]
        assert cached["observation_metrics"]["evidence_cache_hit"]
        await page.evaluate("css=>document.styleSheets[0].insertRule(css)", css)
        changed = await scan()
        assert not changed["observation_metrics"]["collection_cache_hit"]
        assert not changed["observation_metrics"]["evidence_cache_hit"]
        assert claim not in str(changed["research_chunks"])
        assert not (changed.get("directory") or {}).get("rows")
        await page.evaluate("document.styleSheets[0].deleteRule(0)")
        restored = await scan()
        assert restored["directory"]["rows"] and claim in str(restored["research_chunks"])


@pytest.mark.browser
async def test_unpainted_text_cannot_certify_a_record_or_survive_style_changes(catalog_page, monkeypatch):  # noqa: F811
    monkeypatch.setattr(semantic_observer, "time", SimpleNamespace(
        monotonic=lambda: 1, perf_counter=semantic_observer.time.perf_counter))
    page, observer = catalog_page, semantic_observer.Observer()
    fact = "Each product is measured by a calibrated laboratory instrument."
    controls = [
        "transform:scale(0)", "font-size:0", "clip-path:inset(100%)", "height:0;overflow:hidden",
        "color:transparent", "width:0;overflow:clip", "filter:opacity(0)", "-webkit-text-fill-color:transparent",
    ]
    await page.set_content(markup(more=f"<p><span>{fact}</span></p>"))

    async def scan():
        return await observer.observe(page, "t1", goal="Measure records", directory=ENTITY,
                                      structure=True, research=True)

    for rule in controls:
        first = await scan()
        assert first["directory"]["rows"] and fact in str(first["research_chunks"])
        await page.evaluate("css=>document.styleSheets[0].insertRule('article span {display:block;'+css+'}')", rule)
        changed = await scan()
        assert not changed["observation_metrics"]["collection_cache_hit"], rule
        assert not changed["observation_metrics"]["evidence_cache_hit"], rule
        assert not (changed.get("directory") or {}).get("rows"), rule
        assert fact not in str(changed["research_chunks"]) and fact not in changed["text"], rule
        assert fact not in str(observer.structural_groups), rule
        await page.evaluate("document.styleSheets[0].deleteRule(0)")


@pytest.mark.browser
async def test_projected_controls_and_feedback_do_not_echo_private_values(catalog_page):  # noqa: F811
    page, observer = catalog_page, semantic_observer.Observer()
    fields = """<form><input type=search aria-label=Find value=MARK_QUERY>
        <input name=pin autocomplete=one-time-code value=MARK_PIN>
        <textarea aria-label=Comments>MARK_NOTE</textarea></form>
        <button aria-describedby=tip>Info</button><aside hidden id=tip><textarea>MARK_TIP</textarea></aside>
        <div role=status><textarea>MARK_STATUS</textarea></div>
        <h2><span style="opacity:0">MARK_GHOST</span> news</h2>
        <div>https://example.test/path?signature=MARK_SECRET</div>
        <div>private_key=MARK_KEY</div><span>Authorization: Basic MARK_BASIC</span>"""
    await page.set_content(markup(fields))
    for mode in ({"structure": True}, {"structure": "enumeration"}, {"directory": ENTITY}):
        data = await observer.observe(page, "t1", **mode)
        assert "MARK_" not in json.dumps(data)
        assert "MARK_" not in json.dumps(observer.structural_groups)
        if "structure" in mode:
            search = next(item for item in data["elements"] if item["name"] == "Find")
            assert search["actionable"]
            await observer.resolve(decision("SEARCH", text="query", target={"element_id": search["element_id"]}),
                                   page, "t1")


@pytest.mark.browser
async def test_credential_hints_do_not_disable_related_public_search_or_controls(catalog_page):  # noqa: F811
    await catalog_page.set_content("""<main><h1>Account records</h1>
        <input aria-label="Refresh token" value=MARK_REFRESH>
        <textarea aria-label=Authorization>MARK_AUTH</textarea>
        <input placeholder=Password aria-label=Entry value=MARK_PASSWORD>
        <div contenteditable=true role=textbox aria-label=Passcode>MARK_CODE</div>
        <div contenteditable aria-label="Private key">MARK_PRIVATE</div>
        <div contenteditable=plaintext-only aria-label="One time code">MARK_PLAIN</div>
        <input aria-label="Search authorization records" type=search value=public>
        <input aria-label="Pinpoint" name=address value=public>
        <button type=button>Refresh token list</button></main>""")
    for options in ({}, {"structure": "interactive"}, {"structure": True}, {"directory": ENTITY}):
        obs = await semantic_observer.Observer().observe(catalog_page, "t1", **options)
        assert "MARK_" not in json.dumps(obs)
        names = {e["name"] for e in obs["elements"] if e["actionable"]}
        assert names == {"Search authorization records", "Pinpoint", "Refresh token list"}
        assert obs["headings"] == ["Account records"]


@pytest.mark.browser
async def test_assisted_reobservation_keeps_stable_input_and_rejects_changed_private_fields(catalog_page):  # noqa: F811
    page, observer = catalog_page, semantic_observer.Observer()
    await page.set_content("""<form><input name=destination type=hidden value=north>
        <input aria-label=Name value=Pat><button>Finish</button></form>""")
    first = await observer.observe(page, "t1", structure="interactive")
    approved = await observer.observe(page, "t1")
    assert first["fingerprint"] == approved["fingerprint"]
    assert next(r for r in approved["elements"] if r["name"] == "Name")["value"] == "Pat"
    submit = next(r for r in approved["elements"] if r["name"] == "Finish")
    request = decision("CLICK", target={"element_id": submit["element_id"]})
    await observer.resolve(request, page, "t1")
    await page.locator("input[type=hidden]").evaluate("e=>e.value='south'")
    with pytest.raises(ValueError, match="changed|stale"):
        await observer.resolve(request, page, "t1")
    changed = await observer.observe(page, "t1")
    assert changed["fingerprint"] != approved["fingerprint"]
    assert "south" not in json.dumps(changed)


@pytest.mark.browser
async def test_inline_tags_and_categories_do_not_become_capability_claims(catalog_page):  # noqa: F811
    html = "".join(f"""<article><h2><a href="/{i}">Product {i}</a></h2>
        <p><span itemprop="keywords subject">Unrelated tag.</span> Light and durable.</p>
        <p><span itemprop="category kind">Measuring tool</span></p></article>""" for i in (1, 2))
    await catalog_page.set_content(f"<main><h1>Products</h1><p>2 products</p>{html}</main>")
    batch = await catalog_page.evaluate(READ_DIRECTORY)
    assert len(batch["rows"]) == 2
    for row in batch["rows"]:
        assert row["topics"] == ["Unrelated tag."]
        assert row["category"] == "Measuring tool"
        assert row["description"] == "Light and durable."


@pytest.mark.browser
async def test_nested_aria_metadata_preserves_provenance(catalog_page):  # noqa: F811
    for kind in ("Tags", "tOPic", "Keywords", "Category", "Title", "Name"):
        html = "".join(f"""<article><h2><a href="/{i}">Product {i}</a></h2>
            <div><span aria-label="{kind}">Precision instrument.</span> Calibrated daily.</div>
            </article>""" for i in (1, 2))
        await catalog_page.set_content(f"<main><h1>Products</h1><p>2 products</p>{html}</main>")
        batch = await catalog_page.evaluate(READ_DIRECTORY)
        assert len(batch["rows"]) == 2
        for item in batch["rows"]:
            assert item["description"] == "Calibrated daily."
            if kind == "Category":
                assert item["category"] == "Precision instrument."
            elif kind in {"Title", "Name"}:
                assert item["classification_conflict"]
            else:
                assert item["topics"] == ["Precision instrument."]


@pytest.mark.browser
async def test_names_from_hidden_descendants_and_list_metadata_remain_private(catalog_page):  # noqa: F811
    page, observer = catalog_page, semantic_observer.Observer()
    await page.set_content("""<main aria-labelledby=hidden><h1>Catalog</h1>
        <div hidden id=hidden>MARK_REGION</div>
        <button>Next <span style="opacity:0">MARK_BUTTON</span></button>
        <label>Search<span aria-hidden=true>MARK_LABEL</span><input type=search></label>
        <ol><li><strong hidden>MARK_LIST</strong>
          <p>This public document contains explanatory data on a sensitive subject.</p></li></ol>
      </main>""")
    data = await observer.observe(page, "t1", structure=True, research=True)
    leaked = [k for k, v in data.items() if "MARK_" in json.dumps(v)]
    assert not leaked


@pytest.mark.browser
async def test_an_assisted_typed_name_survives_verified_reobservation(catalog_page):  # noqa: F811
    from unittest.mock import AsyncMock

    from app.agent.controller import Controller
    from app.security import Policy

    runner = SimpleNamespace(cfg={"navigation_timeout_ms": 2500}, objective="Type the authorized name",
                             policy=Policy(["example.test"]), options={}, response_for=lambda _: None,
                             screenshot=AsyncMock(return_value=None))
    page = catalog_page
    await page.set_content("""<form onsubmit="event.preventDefault();document.querySelector('output').textContent='Registered'">
        <label>Name<input name=given_name required></label>
        <input name=hidden type=hidden value=metadata>
        <button>Finish</button></form><output>Pending</output>""")
    controller = Controller(runner, page.context, page, {})
    observed = await controller.observe(structure="interactive")
    field = next(e for e in observed["elements"] if e["name"] == "Name")
    request = decision("TYPE", text="Ada", target={"element_id": field["element_id"]})
    assert controller.needs_review(request, "assisted")
    approved = await controller.observe()
    assert observed["fingerprint"] == approved["fingerprint"]
    result = await controller.act(request, {"allow_form_input": True}, approved=True)
    assert result["interaction"]["verified"]
    filled = await controller.observe(structure="interactive")
    assert next(e for e in filled["elements"] if e["name"] == "Name")["value"] == "Ada"
    finish = next(e for e in filled["elements"] if e["name"] == "Finish")
    submit = decision("CLICK", target={"element_id": finish["element_id"]}, expected_text="Registered")
    result = await controller.act(submit, {"allow_form_input": True})
    assert result["interaction"]["verified"]


def assisted_controller(page, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    from app.agent import runner as core
    from app.agent.controller import Controller
    from app.security import Policy

    async def approved(fn):
        if fn.__name__ == "read_review":
            return True, None

    monkeypatch.setattr(core, "database_call", approved)
    runner = SimpleNamespace(cfg={"navigation_timeout_ms": 2500}, objective="List all torque wrenches",
                             policy=Policy(["example.test"]), options={}, response_for=lambda _: None,
                             screenshot=AsyncMock(return_value=None), mode="assisted", gate=asyncio.Event())
    runner.gate.set()
    controller = Controller(runner, page.context, page, {})

    async def review(data, href=URL + "?page=2", request=None):
        proposed = request or decision("NAVIGATE", url=href)
        return await core.AgentRunner.review(runner, 1, proposed, controller, data)

    return controller, review


@pytest.mark.browser
async def test_assisted_review_replays_the_same_projection_after_route_fallback(catalog_page, monkeypatch):  # noqa: F811
    page = catalog_page
    await page.set_content(markup('<form><label>Find<input type=search value=private></label>'
                                  '<input name=revision type=hidden value=1></form>'
                                  '<a rel=next href="?page=2">Next</a>'))
    controller, review = assisted_controller(page, monkeypatch)
    fallback = await controller.observe(directory=ENTITY)
    current = await controller.observe(structure=True)
    with pytest.raises(ValueError, match="changed|superseded"):
        await review(fallback)
    assert await review(current)
    for options in ({"directory": ENTITY}, {"structure": True}, {"structure": "enumeration"},
                    {"structure": "interactive"}, {"research": True}, {}):
        observation = await controller.observe(**options)
        assert await review(observation)
        data = await controller.observe(**options)
        await page.locator("[type=hidden]").evaluate("e=>e.value+='1'")
        with pytest.raises(ValueError, match="changed"):
            await review(data)


@pytest.mark.browser
async def test_scoped_approval_preserves_prior_exclusions_and_charges_no_extra_expansion(catalog_page, monkeypatch):  # noqa: F811
    page = catalog_page
    await page.set_content('<a href="?page=2">Next record</a><a href="?page=3">Another record</a>'
                           '<a id=last href="?page=4">Last</a><button>Filter</button>')
    controller, review = assisted_controller(page, monkeypatch)
    await controller.observe(structure=True)
    observer = controller.observer
    for index, query in enumerate(("Next", "Record", "Last"), 1):
        observer.request_controls(page, controller.active, query)
        snapshot = await controller.observe(structure=True)
        href = URL + f"?page={index + 1}"
        assert [element["href"] for element in snapshot["elements"]] == [href]
        seen = observer.expanded_nodes.copy()
        if query == "Last":
            await page.locator("#last").evaluate("e=>e.href='?page=5'")
            with pytest.raises(ValueError, match="changed"):
                await review(snapshot, href)
        else:
            assert await review(snapshot, href)
        assert observer.expansions == index and observer.expanded_nodes == seen
    for _ in range(3):
        observer.request_controls(page, controller.active, "Record")
        assert not (await controller.observe())["elements"]
    with pytest.raises(ValueError, match="expansion budget exhausted"):
        observer.request_controls(page, controller.active, "Filter")


@pytest.mark.browser
async def test_assisted_approval_never_binds_a_changed_redacted_link(catalog_page, monkeypatch):  # noqa: F811
    page = catalog_page
    controller, review = assisted_controller(page, monkeypatch)
    for options in ({}, {"structure": True}, {"directory": ENTITY}):
        await page.set_content('<a href="/first?signature=MARK_ONE" rel="next">Next</a>')
        await page.locator("a").focus()
        before = await controller.observe(**options)
        target, = before["elements"]
        assert target["href"] == "[redacted]" and "MARK_" not in json.dumps(before)
        press = decision("PRESS_KEY", key="Enter", target={"element_id": target["element_id"]})
        assert await review(before, request=press)
        initial = await controller.observe(**options)
        await page.locator("a").evaluate("e=>e.href='/first?signature=MARK_TWO'")
        with pytest.raises(ValueError, match="changed"):
            await review(initial, request=press)
        with pytest.raises(ValueError):
            await controller.observer.resolve(press, page, controller.active)
        after = await controller.observe(**options)
        # The guard must not publish a hash of the changed secret either.
        assert initial["fingerprint"] == after["fingerprint"] and "MARK_" not in json.dumps(after)


@pytest.mark.browser
@pytest.mark.parametrize("shadow", [False, True])
async def test_active_modal_projects_public_controls_and_suppresses_background_evidence(catalog_page, shadow):  # noqa: F811
    page, observer = catalog_page, semantic_observer.Observer()
    await page.set_content(markup('<button>Background</button><div id=host></div>'))
    await page.evaluate("""shadow=>{
        const host=document.getElementById('host');
        const root=shadow?host.attachShadow({mode:'open'}):host;
        root.innerHTML='<dialog><h2>Review</h2><input type=password value=MARK_PIN>'
          +'<button>Dismiss</button><span style="color:transparent">MARK_HIDDEN</span></dialog>';
        root.querySelector('dialog').showModal();
    }""", shadow)
    data = await observer.observe(page, "t1", directory=ENTITY, structure=True, research=True)
    assert data["observation_metrics"]["blocking_modal"] and data["headings"] == ["Review"]
    assert not data.get("directory") and not data.get("research_chunks") and not observer.structural_groups
    assert "MARK_" not in json.dumps(data)
    assert [e["name"] for e in data["elements"] if e["actionable"]] == ["Dismiss"]


@pytest.mark.browser
async def test_delayed_permitted_frame_can_use_remaining_shared_inspection_time(catalog_page, monkeypatch):  # noqa: F811
    import asyncio

    page = catalog_page
    await page.set_content('<iframe srcdoc="<button>Review</button>"></iframe>')
    observer = semantic_observer.Observer()
    check = observer.frame_allowed
    calls = 0

    async def delayed(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(.55)
        return await check(*args)

    monkeypatch.setattr(observer, "frame_allowed", delayed)
    observation = await observer.observe(page, "t1", structure=True)
    assert calls >= 2 and observation["observation_metrics"]["frames_observed"] == 1
    assert any(e["name"] == "Review" and e["actionable"] for e in observation["elements"])


@pytest.mark.browser
@pytest.mark.parametrize("child", [False, True])
async def test_replaced_documents_with_only_hidden_fields_expire_approvals(catalog_page, monkeypatch, child):  # noqa: F811
    page = catalog_page
    content = "<main>Inventory<form><input type=hidden name=revision value=MARK_ONE></form></main>"
    await page.set_content(f'<iframe srcdoc="{content}"></iframe>' if child else content)
    controller, review = assisted_controller(page, monkeypatch)
    snapshot = await controller.observe(structure=True)
    assert not snapshot["elements"] and "MARK_" not in json.dumps(snapshot)
    if child:
        assert snapshot["observation_metrics"]["frames_observed"] == 1
    scope = page.frames[-1]
    await scope.evaluate("""()=>{
      const replacement=document.documentElement.cloneNode(true);
      replacement.querySelector('input').value='MARK_TWO';
      document.documentElement.replaceWith(replacement);
    }""")
    with pytest.raises(ValueError, match="changed"):
        await review(snapshot)


@pytest.mark.browser
async def test_action_receipts_never_republish_private_resolution_metadata(catalog_page):  # noqa: F811
    from app.agent.controller import Controller

    await catalog_page.set_content("""<input type=password value=MARK_AUTH>
        <main aria-labelledby=private><div hidden id=private>MARK_REGION</div>
        <button id="go-MARK_AUTH" onclick="this.nextElementSibling.innerText='Finished'">Check MARK_AUTH</button>
        <output>Ready</output></main>""")
    controller = Controller(SimpleNamespace(cfg={"navigation_timeout_ms": 2000}), catalog_page.context, catalog_page, {})
    data = await controller.observer.observe(catalog_page, "t1", structure=True)
    item = next(e for e in data["elements"] if e["role"] == "button")
    assert "MARK_" not in json.dumps(data)
    action = decision("CLICK", target={"element_id": item["element_id"]}, expected_text="Finished")
    result = await controller.act(action, {}, read_only=True)
    assert result["interaction"]["verified"]
    assert result["semantic"]["name"] == item["name"]
    assert "MARK_" not in json.dumps([result, controller.engine.trace])


@pytest.mark.browser
async def test_nested_tags_and_denial_order_do_not_establish_identity(catalog_page):  # noqa: F811
    from test_collection_observation import directory
    from app.agent.directory import directory_result

    cases = [
        '<p><a rel="nofollow TAG" href="/notes">This is a torque wrench.</a></p>',
        'This is not a torque wrench.<p>This is a torque wrench.</p>',
        '<p>This is a torque wrench.</p><p>This is not a torque wrench.</p>',
        '<p>This is a hand saw.</p>',
        '<p>This is not a torque wrench.</p><p><span itemprop="keywords">Example</span></p>'
        '<p>This is a torque wrench.</p>',
    ]
    for body in cases:
        await catalog_page.set_content("<main><h1>Products</h1><p>2 products</p>"
                                       + cards(body, category="") + "</main>")
        batch = await catalog_page.evaluate(READ_DIRECTORY, {"subject": "torque wrenches"})
        state = directory(batch)
        assert len(state["records"]) == 2
        assert not directory_result(state)["claims"], body
