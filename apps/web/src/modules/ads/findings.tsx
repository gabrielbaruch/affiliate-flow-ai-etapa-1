import type { Finding } from "./types";

export function Findings({ findings }: { findings: Finding[] }) {
  return (
    <dl className="findings">
      {findings.map(({ key, label, items }) => (
        <div key={key}>
          <dt>{label}</dt>
          {items.map((item) => (
            <dd key={item}>{item}</dd>
          ))}
        </div>
      ))}
    </dl>
  );
}
