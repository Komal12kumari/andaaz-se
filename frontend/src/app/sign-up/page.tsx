import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/auth-form";

export const metadata: Metadata = { title: "Create an account" };

export default function Page() {
  return <AuthForm kind="sign-up" />;
}
