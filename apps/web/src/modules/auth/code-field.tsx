type Props = { id: string; label: string; recovery?: boolean; autoFocus?: boolean };

/** Campo do código de 6 dígitos ou, quando permitido, de um código de recuperação. */
export function CodeField({ id, label, recovery = false, autoFocus = false }: Props) {
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        name="code"
        autoComplete="one-time-code"
        inputMode={recovery ? "text" : "numeric"}
        autoCapitalize="characters"
        spellCheck={false}
        minLength={6}
        maxLength={40}
        autoFocus={autoFocus}
        required
      />
    </>
  );
}
