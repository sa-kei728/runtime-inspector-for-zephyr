import {
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import { clock, compact, moment } from "./format.ts";
import type { Point } from "./history.ts";
import { useText } from "./language.tsx";
import type { Messages } from "./messages.ts";
import { bandPath, linePath, nearest, rangeOf, scale, ticks, type Range } from "./plot.ts";

const HEIGHT = 200;
const LEFT = 56;
const RIGHT = 12;
const TOP = 10;
const BOTTOM = 24;
const SHORTEST_SPAN_MS = 60_000;
const SHORTEST_DRAG = 5; // pixels. Less is a click

interface TrendProps {
  title: string;
  points: readonly Point[];
  now?: number; // the end of the time axis, so that missing data at the end shows as a hole
  show: (value: number) => string;
  range?: Range; // without it, the axis follows the values
  past?: { span: Range; zoom: (span: Range) => void }; // the time axis, instead of the last minutes
}

export function Trend({ title, points, now = 0, show, range, past }: TrendProps) {
  const t = useText();
  const when = past ? moment : clock;
  const text = ({ value, extent }: Point) =>
    extent && extent[0] !== extent[1] ? t.chart.average(show(extent[0]), show(extent[1]), show(value)) : show(value);

  return (
    <figure className="trend">
      <figcaption>
        <span>{title}</span>
        <strong>{past ? rangeText(points, show, t) : lastText(points, show, t)}</strong>
      </figcaption>
      <Plot
        {...{ title, points, when, text }}
        span={past?.span ?? recentSpan(points, now)}
        marks={ticks(range ?? rangeOf(points))}
        zoom={past?.zoom}
      />
      <PointTable {...{ title, points, when, text }} />
    </figure>
  );
}

function lastText(points: readonly Point[], show: (value: number) => string, t: Messages): string {
  const last = points.at(-1);
  return last ? show(last.value) : t.chart.noData;
}

function rangeText(points: readonly Point[], show: (value: number) => string, t: Messages): string {
  if (!points.length) return t.chart.noData;
  const [lowest, highest] = rangeOf(points);
  return lowest === highest ? show(lowest) : t.chart.range(show(lowest), show(highest));
}

/** The time axis that ends now, or at the last point when that is later. */
function recentSpan(points: readonly Point[], now: number): Range {
  const end = Math.max(now, points.at(-1)?.time ?? 0);
  return [Math.min(points[0]?.time ?? end, end - SHORTEST_SPAN_MS), end];
}

interface PointsProps {
  title: string;
  points: readonly Point[];
  when: (time: number) => string;
  text: (point: Point) => string;
}

interface PlotProps extends PointsProps {
  span: Range; // of the time axis
  marks: number[]; // of the axis of the values
  zoom?: (span: Range) => void; // shows a band around the line too, for points that are averages
}

/** The drawing. The user can point at it, step through the points, and drag over a time to zoom. */
function Plot({ title, points, when, text, span: [start, end], marks, zoom }: PlotProps) {
  const t = useText();
  const [width, setWidth] = useState(640);
  const [chosen, setChosen] = useState<number | null>(null); // time of a point
  const [drag, setDrag] = useState<Range | null>(null); // from where to where, in pixels
  const box = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!box.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(entry!.contentRect.width, 200)));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const x = scale([start, end], [LEFT, width - RIGHT]);
  const y = scale([marks[0]!, marks.at(-1)!], [HEIGHT - BOTTOM, TOP]);
  const at = chosen === null || !points.length ? null : nearest(points, chosen);
  const point = at === null ? null : points[at]!;

  const timeAt = scale([LEFT, width - RIGHT], [start, end]);
  const placeOf = (event: PointerEvent<SVGSVGElement>) =>
    Math.min(Math.max(event.clientX - event.currentTarget.getBoundingClientRect().left, LEFT), width - RIGHT);
  const follow = (event: PointerEvent<SVGSVGElement>) => {
    if (drag) setDrag([drag[0], placeOf(event)]);
    if (points.length) setChosen(points[nearest(points, timeAt(placeOf(event)))]!.time);
  };
  const startDrag = (event: PointerEvent<SVGSVGElement>) => {
    if (!zoom || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId); // the drag may end beside the chart
    setDrag([placeOf(event), placeOf(event)]);
  };
  const endDrag = (event: PointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    const [from, to] = [drag[0], placeOf(event)].toSorted((a, b) => a - b) as [number, number];
    if (to - from >= SHORTEST_DRAG) zoom?.([Math.floor(timeAt(from)), Math.ceil(timeAt(to))]);
    setDrag(null);
  };
  const step = (event: KeyboardEvent) => {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!by || !points.length) return;
    event.preventDefault();
    const next = (at ?? points.length - 1) + by;
    setChosen(points[Math.min(Math.max(next, 0), points.length - 1)]!.time);
  };

  return (
    <div className="plot" ref={box}>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        tabIndex={0}
        aria-label={t.chart.label(title)}
        onPointerMove={follow}
        onPointerLeave={() => setChosen(null)}
        onPointerDown={startDrag}
        onPointerUp={endDrag}
        onPointerCancel={() => setDrag(null)}
        className={zoom && "zoomable"}
        onKeyDown={step}
        onBlur={() => setChosen(null)}
      >
        {marks.map((mark) => (
          <g key={mark}>
            <line className="grid" x1={LEFT} x2={width - RIGHT} y1={y(mark)} y2={y(mark)} />
            <text x={LEFT - 8} y={y(mark)} dy="0.32em" textAnchor="end">
              {compact(mark)}
            </text>
          </g>
        ))}
        <text x={LEFT} y={HEIGHT - 6}>
          {when(start)}
        </text>
        <text x={width - RIGHT} y={HEIGHT - 6} textAnchor="end">
          {when(end)}
        </text>
        {zoom && <path className="band" d={bandPath(points, x, y)} data-testid="band" />}
        <path className="line" d={linePath(points, x, y)} data-testid="line" />
        {drag && (
          <rect
            className="selection"
            x={Math.min(...drag)}
            width={Math.abs(drag[1] - drag[0])}
            y={TOP}
            height={HEIGHT - BOTTOM - TOP}
          />
        )}
        {point && (
          <>
            <line className="crosshair" x1={x(point.time)} x2={x(point.time)} y1={TOP} y2={HEIGHT - BOTTOM} />
            <circle className="dot" cx={x(point.time)} cy={y(point.value)} r={5} />
          </>
        )}
      </svg>
      {point && (
        <div
          className={x(point.time) > width / 2 ? "tooltip before" : "tooltip"}
          style={{ "--at": `${x(point.time)}px`, top: TOP } as CSSProperties}
          role="status"
        >
          <strong>{text(point)}</strong> {when(point.time)}
        </div>
      )}
    </div>
  );
}

function PointTable({ title, points, when, text }: PointsProps) {
  const t = useText();
  const [isOpen, setOpen] = useState(false);
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>{t.chart.table}</summary>
      {isOpen && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{t.chart.time}</th>
                <th className="number">{title}</th>
              </tr>
            </thead>
            <tbody>
              {points.toReversed().map((point) => (
                <tr key={point.time}>
                  <td>{when(point.time)}</td>
                  <td className="number">{text(point)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  );
}

/** A small line without axes. The number beside it says what it is. */
export function Sparkline({ points, now, range }: { points: readonly Point[]; now: number; range?: Range }) {
  const [width, height] = [120, 24];
  const [low, high] = range ?? rangeOf(points);
  const x = scale(recentSpan(points, now), [2, width - 2]);
  const y = low === high ? () => height / 2 : scale([low, high], [height - 3, 3]);
  return (
    <svg className="sparkline" width={width} height={height} aria-hidden="true">
      <path className="line" d={linePath(points, x, y)} />
    </svg>
  );
}

export function Meter({ share, isHigh = false }: { share: number | null; isHigh?: boolean }) {
  if (share === null) return null;
  return (
    <svg className={isHigh ? "meter high" : "meter"} width={80} height={8} aria-hidden="true">
      <rect className="track" width={80} height={8} rx={4} />
      <rect className="fill" width={Math.min(share, 100) * 0.8} height={8} rx={4} />
    </svg>
  );
}
