import { card, pad, heading, small, sectionHead } from "../ui";
import { describeVolumeBuckets } from "./volume-buckets";
import type { DashboardResponse } from "@/types/logs.dto";

const fills = ["fill-p1", "fill-p2", "fill-p3", "fill-p4"];
function Legend() {
  return (
    <div className="flex flex-wrap gap-3 text-[.79rem] text-muted [&>span]:flex [&>span]:items-center [&>span]:gap-[5px] [&_i]:size-[9px] [&_i]:rounded-[2px]">
      <span>
        <i className="bg-p1" />
        P1 Critical
      </span>
      <span>
        <i className="bg-p2" />
        P2 High
      </span>
      <span>
        <i className="bg-p3" />
        P3 Medium
      </span>
      <span>
        <i className="bg-p4" />
        P4 Low
      </span>
    </div>
  );
}
export default function VolumeChart({
  report,
}: {
  report?: DashboardResponse;
}) {
  const minutes = report
    ? (Date.parse(report.scope.to) - Date.parse(report.scope.from)) / 60000
    : 0;
  const step = (report?.intervalSeconds ?? 60) / 60;
  const bins = report ? describeVolumeBuckets(report) : [];
  const max = Math.max(
    4,
    ...bins.map(({ total }) => Math.ceil(total / 20) * 20),
  );
  const sparseLongRange =
    step >= 1440 && bins.filter(({ total }) => total > 0).length <= 4;
  const unit = step >= 1440 ? "day" : step >= 60 ? "hour" : "minute";
  const labelStride = Math.max(1, Math.ceil(bins.length / 6));
  return (
    <section className={[card, pad, "mb-[15px]"].join(" ")}>
      <header className={sectionHead}>
        <div>
          <h2 className={heading}>Log volume by priority</h2>
          {bins.length > 0 && (
            <small className={small}>
              Matching events per{" "}
              {step / { day: 1440, hour: 60, minute: 1 }[unit]}-{unit} bucket ·
              Axis shows bucket starts in UTC
            </small>
          )}
        </div>
        <Legend />
      </header>
      {!bins.length ? (
        <p className="h-[154px] p-5 text-muted">
          Select a valid time range to view the trend.
        </p>
      ) : (
        <div
          role="img"
          aria-label={
            "Matching events by priority, UTC. " +
            bins.map(({ tooltip }) => tooltip).join("; ")
          }
          className="@container mt-3.5 grid h-[154px] grid-cols-[38px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] text-xs text-muted"
        >
          <div className="flex flex-col justify-between pr-2 pb-5 text-right">
            {[1, 0.75, 0.5, 0.25, 0].map((n) => (
              <span key={n}>{max * n}</span>
            ))}
          </div>
          <div className="mb-[18px] flex items-end justify-around border-b border-line bg-[repeating-linear-gradient(to_top,#e7eef7_0_1px,transparent_1px_25%)]">
            {bins.map(({ start, counts, total, tooltip }, index) => {
              const hasEvents = total > 0;
              return (
                <div
                  key={index}
                  className="group relative mx-0.5 h-full min-w-0 basis-[38px]"
                >
                  <svg
                    viewBox={"0 0 1 " + max}
                    preserveAspectRatio="none"
                    className="absolute inset-0 size-full"
                  >
                    <title>{tooltip}</title>
                    {counts.map((count, i) => (
                      <rect
                        key={i}
                        x="0"
                        width="1"
                        y={
                          max -
                          counts.slice(0, i + 1).reduce((a, b) => a + b, 0)
                        }
                        height={count}
                        className={fills[i]}
                      />
                    ))}
                  </svg>
                  {(index % labelStride === 0 ||
                    (sparseLongRange && hasEvents)) && (
                    <span
                      className={`absolute top-full left-1/2 -translate-x-1/2 pt-1 whitespace-nowrap group-last:right-0 group-last:left-auto group-last:translate-x-0 max-[650px]:text-[.63rem] ${!hasEvents && index % (2 * labelStride) ? "@max-[30rem]:hidden" : ""}`}
                    >
                      {minutes >= 1440
                        ? start.slice(5, 10)
                        : start.slice(11, 16)}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
