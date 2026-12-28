// A file input whose button and note are in the language of the page. The browser's own are in that of the browser.

import { useState, type ChangeEvent } from "react";
import { useText } from "./language.tsx";

interface FileFieldProps {
  label: string;
  name: string;
  onChange?: (event: ChangeEvent<HTMLInputElement>) => void;
}

export function FileField({ label, name, onChange }: FileFieldProps) {
  const t = useText();
  const [chosen, setChosen] = useState<string | null>(null);
  return (
    <label>
      {label}{" "}
      <span className="file">
        {/* It lies over the button and the name, unseen, so that clicks and dropped files still reach it. */}
        <input
          type="file"
          name={name}
          accept=".json"
          aria-label={label}
          onChange={(event) => {
            setChosen(event.target.files?.[0]?.name ?? null);
            onChange?.(event);
          }}
        />
        <span className="button" aria-hidden="true">
          {t.compare.chooseFile}
        </span>{" "}
        <span aria-hidden="true">{chosen ?? t.compare.noFile}</span>
      </span>
    </label>
  );
}
