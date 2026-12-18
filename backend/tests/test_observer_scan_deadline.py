"""Deterministic virtual clock advances inside an inline page's DOM scan."""

import pytest

from test_environment_intelligence import lab, read  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.usefixtures("lab")]


async def delay_first_control(scope, persistent=False):
    # Simulate the browser losing its time slice just after the first control.
    # Playwright and Python continue to use their own unmodified clocks.
    await scope.evaluate("""persistent => {
        const now = performance.now.bind(performance);
        const rect = Element.prototype.getBoundingClientRect;
        let advance = 0;
        performance.now = () => now() + advance;
        Element.prototype.getBoundingClientRect = function() {
            if (this.id === 'cut' && (!advance || persistent)) advance += 600;
            return rect.call(this);
        };
    }""", persistent)


@pytest.mark.parametrize("embedded", [False, True])
async def test_underfilled_scan_recovers_within_existing_retry(lab, embedded):  # noqa: F811
    body = "<button id=cut>View</button><button>Export</button>"
    await lab.page.set_content(f'<iframe srcdoc="{body}"></iframe>' if embedded else body)
    await delay_first_control(lab.page.frames[1] if embedded else lab.page)
    obs = await read(lab)
    assert [e["name"] for e in obs["elements"]] == ["View", "Export"]
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert obs["observation_metrics"]["control_scan_timeouts"] == 1
    assert not obs["observation_metrics"]["truncated"]


async def test_deadline_during_expansion_preserves_window_and_budget(lab):  # noqa: F811
    await read(lab, "<button id=cut>View</button><button>Export</button>")
    await delay_first_control(lab.page)
    lab.observer.request_controls(lab.page, "t1", "Export")
    obs = await read(lab)
    assert [e["name"] for e in obs["elements"]] == ["Export"]
    assert obs["observation_metrics"]["expansion"] == "matched"
    assert obs["observation_metrics"]["expansions_remaining"] == 5
    assert obs["observation_metrics"]["read_attempts"] == 2


async def test_persistent_scan_deadline_stays_partial_after_two_reads(lab):  # noqa: F811
    await lab.page.set_content("<button id=cut>View</button><button>Export</button>")
    await delay_first_control(lab.page, persistent=True)
    obs = await read(lab)
    assert [e["name"] for e in obs["elements"]] == ["View"]
    assert obs["observation_metrics"]["read_attempts"] == 2
    assert obs["observation_metrics"]["control_scan_timeouts"] == 2
    assert obs["observation_metrics"]["truncated"]
    assert not obs["observation_metrics"]["control_changes"]["scan_complete"]


async def test_hard_node_limit_cannot_buy_an_extra_scan(lab):  # noqa: F811
    await lab.page.set_content("<main></main>")
    await lab.page.evaluate("""() => {
        performance.now = () => 0;
        document.querySelector('main').innerHTML = '<span></span>'.repeat(6001) + '<button>Outside</button>';
    }""")
    obs = await read(lab)
    assert not obs["elements"]
    assert obs["observation_metrics"]["scanned_nodes"] == 6000
    assert obs["observation_metrics"]["truncated"]
    assert obs["observation_metrics"]["read_attempts"] == 1
