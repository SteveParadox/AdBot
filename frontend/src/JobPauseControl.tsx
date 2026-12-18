import type { Job } from "./api";
import { Button } from "./ui";

export function JobPauseControl({
  job,
  busy,
  agent = false,
  request,
}: {
  job: Pick<Job, "status" | "pause_requested">;
  busy: boolean;
  agent?: boolean;
  request: (action: "pause" | "resume") => void;
}) {
  const resume = job.status === "paused" || job.pause_requested === true;
  const held = job.status === "queued" && resume;
  const active = ["running", "paused", "waiting_user"].includes(job.status);
  const disabled = busy || !(active || held);
  return (
    <Button
      variant="outline"
      title={held ? "This job is paused in the queue" : undefined}
      disabled={disabled}
      onClick={() => {
        if (!disabled) request(resume ? "resume" : "pause");
      }}
    >
      {resume ? "Resume" : "Pause"}{agent ? " agent" : ""}
    </Button>
  );
}
