// Which target the page shows, and the choice of another one.

import { useId, useState, type FormEvent } from "react";
import { post, type Kept, type Target } from "./api.ts";
import { useLoaded } from "./dashboard.ts";
import { uptime } from "./format.ts";
import { useText } from "./language.tsx";
import { say, type Messages } from "./messages.ts";

const ADDRESS = /^([^\s:]+)(?::(\d+))?$/;

export function TargetLine({ target }: { target: Target }) {
  const t = useText();
  const [isOpen, setOpen] = useState(false);
  const { address, firmware, uptime_ms } = target;
  const isNeeded = address === null;
  return (
    <section className="target" aria-label={t.target.title}>
      {isNeeded ? (
        <p>{t.target.none}</p>
      ) : (
        <p>
          {t.target.at(
            firmware ? t.target.firmware(firmware.fw, firmware.board, firmware.zephyr) : t.target.noFirmware,
            address,
          )}
          {uptime_ms !== null && t.target.runningFor(uptime(uptime_ms))}{" "}
          <button type="button" aria-expanded={isOpen} onClick={() => setOpen(!isOpen)}>
            {t.target.change}
          </button>
        </p>
      )}
      {(isOpen || isNeeded) && <TargetForm chosen={() => setOpen(false)} />}
    </section>
  );
}

function TargetForm({ chosen }: { chosen: () => void }) {
  const t = useText();
  // What to say is kept as a function, so that it follows the language.
  const [refused, setRefused] = useState<{ why: (t: Messages) => string } | null>(null);
  const { answer } = useLoaded<Kept>("history"); // without a history, there is nothing to suggest
  const known = [...new Set(answer.data?.runs.map((run) => run.address))];
  const list = useId();

  const choose = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = String(new FormData(event.currentTarget).get("address")).trim();
    const [, host, port] = ADDRESS.exec(text) ?? [];
    if (!host) {
      setRefused({ why: (t) => t.target.wrongAddress });
      return;
    }
    const { missing, why } = await post<Target>("target", port ? { host, port: Number(port) } : { host });
    setRefused(missing === null ? null : { why: (t) => say(t, missing, why) });
    if (missing === null) chosen();
  };

  return (
    <form onSubmit={choose}>
      <label>
        {t.target.address} <input type="text" name="address" list={list} placeholder="192.0.2.1" required />
      </label>
      <datalist id={list}>
        {known.map((address) => (
          <option key={address} value={address} />
        ))}
      </datalist>
      <button type="submit">{t.target.connect}</button>
      <span className="note">{t.target.withoutPort}</span>
      {refused && <p role="alert">{t.target.notChanged(refused.why(t))}</p>}
    </form>
  );
}
