"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

export function LogoutButton() {
  const router = useRouter();
  const [failed, setFailed] = useState(false);

  async function handleClick() {
    setFailed(false);
    try {
      const response = await fetch("/api/v1/auth/logout", { method: "POST" });
      if (!response.ok) throw new Error();
      router.replace("/login");
      router.refresh();
    } catch {
      setFailed(true);
    }
  }

  return (
    <>
      {failed && <span role="alert">Não foi possível sair.</span>}
      <button type="button" className="secondary" onClick={handleClick}>
        {failed ? "Tentar de novo" : "Sair"}
      </button>
    </>
  );
}
