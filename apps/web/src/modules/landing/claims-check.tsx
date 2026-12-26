type Props = { checked: boolean; onChange: (checked: boolean) => void };

export function ClaimsCheck({ checked, onChange }: Props) {
  return (
    <label className="check">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      Revisei: o que escrevi é verdade e posso comprovar.
    </label>
  );
}
