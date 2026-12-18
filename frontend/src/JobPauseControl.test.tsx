import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { JobPauseControl } from "./JobPauseControl";

describe("job pause and recovery", () => {
  it.each([false, true])("offers resume after worker recovery, agent view %s", (agent) => {
    const request = vi.fn();
    const button = JobPauseControl({
      job: { status: "queued", pause_requested: true }, agent, busy: false, request,
    });
    const html = renderToStaticMarkup(button);
    expect(html).toContain(agent ? ">Resume agent<" : ">Resume<");
    expect(html).toContain("paused in the queue");
    expect(html).not.toContain("disabled");
    button.props.onClick();
    expect(request).toHaveBeenCalledExactlyOnceWith("resume");
  });

  it.each([
    { status: "running", action: "pause" },
    { status: "waiting_user", action: "pause" },
    { status: "paused", action: "resume" },
    { status: "running", pause_requested: true, action: "resume" },
  ])("dispatches $action while $status", ({ action, ...job }) => {
    const request = vi.fn();
    const button = JobPauseControl({ job, busy: false, request });
    button.props.onClick();
    expect(request).toHaveBeenCalledExactlyOnceWith(action);
  });

  it.each([
    { status: "queued", busy: false },
    { status: "queued", pause_requested: true, busy: true },
    { status: "completed", pause_requested: true, busy: false },
  ])("disables an unavailable control for $status, busy $busy", ({ busy, ...job }) => {
    const request = vi.fn();
    const button = JobPauseControl({ job, busy, request });
    expect(renderToStaticMarkup(button)).toContain("disabled");
    button.props.onClick();
    expect(request).not.toHaveBeenCalled();
  });
});
