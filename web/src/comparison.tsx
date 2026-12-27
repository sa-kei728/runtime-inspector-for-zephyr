// The parts that the comparisons of two results share.

import type { ReactNode } from "react";
import type { Origin } from "./api.ts";
import { isSimulator } from "./simulator.ts";

export function Verdict({ bad, children }: { bad: boolean; children: ReactNode }) {
  return (
    <p role="status">
      <span className={bad ? "badge critical" : "badge good"}>{children}</span>
    </p>
  );
}

interface OriginsProps {
  old: Origin;
  now: Origin;
  warnings: string[];
  simulator: string; // what to say when one of them is from a simulator
}

/** Where both results are from, and why the comparison may mislead. */
export function Origins({ old, now, warnings, simulator }: OriginsProps) {
  return (
    <>
      <p className="note">Old: {describe(old)}</p>
      <p className="note">New: {describe(now)}</p>
      {[old, now].some(({ board }) => isSimulator(board)) && <p>{simulator}</p>}
      {warnings.length > 0 && (
        <ul className="warnings">
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
    </>
  );
}

const describe = ({ fw, board, zephyr, time }: Origin) =>
  `firmware ${fw} on ${board}, Zephyr ${zephyr}, taken ${new Date(time).toLocaleString("sv-SE")}`;

export interface ChangeRow {
  name: string;
  old: string;
  now: string;
  difference: string;
  mark?: string | false; // why it is worse
}

export function ChangeTable({ title, rows }: { title: string; rows: ChangeRow[] }) {
  if (rows.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th className="number">Old</th>
              <th className="number">New</th>
              <th className="number">Difference</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ name, old, now, difference, mark }, i) => (
              <tr key={i}>
                <th scope="row">{name}</th>
                <td className="number">{old}</td>
                <td className="number">{now}</td>
                <td className="number">{difference}</td>
                <td>{mark && <span className="badge critical">{mark}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function Names({ title, names }: { title: string; names: string[] }) {
  if (names.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul>
        {names.map((name, i) => (
          <li key={i}>{name}</li>
        ))}
      </ul>
    </>
  );
}
