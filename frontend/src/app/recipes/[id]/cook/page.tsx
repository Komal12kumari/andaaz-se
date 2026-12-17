import type { Metadata } from "next";
import { RecipeScreen } from "@/features/recipe/recipe-screen";

export const metadata: Metadata = { title: "Cooking" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <RecipeScreen id={(await params).id} view="cook" />;
}
