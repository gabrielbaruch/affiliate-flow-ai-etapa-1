import { redirect } from "next/navigation";

import { LoginForm } from "@/modules/auth/login-form";
import { getAdmin } from "@/modules/auth/session";

export default async function LoginPage() {
  if (await getAdmin()) redirect("/produtos");
  return (
    <main className="login">
      <h1>Affiliate Flow AI</h1>
      <LoginForm />
    </main>
  );
}
