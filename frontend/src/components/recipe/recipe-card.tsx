"use client";

import { Clock, Heart } from "lucide-react";
import Link from "next/link";
import { Cover } from "@/components/recipe/cover";
import { DemoBadge } from "@/components/recipe/badges";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useRecipeActions } from "@/hooks/use-recipes";
import { cookLabel } from "@/lib/recipe-view";
import type { Recipe, SavedRecipe } from "@/types/recipe";

function FavoriteButton({ recipe }: { recipe: SavedRecipe }) {
  const { favorite } = useRecipeActions(recipe.id);
  return (
    <button
      type="button"
      onClick={() => favorite.mutate(!recipe.favorite)}
      disabled={favorite.isPending}
      aria-pressed={recipe.favorite}
      aria-label={`${recipe.favorite ? "Remove" : "Add"} ${recipe.title} ${recipe.favorite ? "from" : "to"} favourites`}
      className="absolute right-3 top-3 z-10 grid size-10 place-items-center rounded-full bg-white/95 text-maroon shadow-sm transition-colors hover:bg-white"
    >
      <Heart className={cn("size-5", recipe.favorite && "fill-terracotta text-terracotta")} aria-hidden="true" />
    </button>
  );
}

/** Pass a SavedRecipe to get the favourite button; a plain sample renders without one. */
export function RecipeCard({ recipe }: { recipe: Recipe | SavedRecipe }) {
  const saved = "favorite" in recipe ? recipe : null;

  return (
    <article data-testid="recipe-card" className="group relative overflow-hidden rounded-2xl border bg-card shadow-sm transition-shadow hover:shadow-md">
      <div className="relative aspect-[4/3] overflow-hidden">
        <Cover art={recipe.art} title={recipe.title} className="transition-transform duration-500 group-hover:scale-[1.03] motion-reduce:transform-none" />
        {recipe.is_demo && <DemoBadge className="absolute left-3 top-3" />}
        {saved?.status === "draft" && (
          <span className="absolute left-3 top-3 rounded-full bg-white px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-maroon">Video saved</span>
        )}
      </div>
      <div className="p-5">
        <p className="text-xs uppercase tracking-[0.16em] text-terracotta-deep">{recipe.cuisine}</p>
        <h3 className="mt-2 text-2xl text-charcoal">
          <Link href={`/recipes/${recipe.id}`} className="after:absolute after:inset-0">
            {recipe.title}
          </Link>
        </h3>
        <p className="mt-2 line-clamp-2 text-sm leading-relaxed text-muted-foreground">{recipe.summary}</p>
        <div className="mt-4 flex items-center justify-between border-t pt-4 text-xs text-muted-foreground">
          <span>
            {cookLabel(recipe.cook)}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Clock className="size-3.5" aria-hidden="true" />
            {saved?.status === "draft" ? "Not processed yet" : formatDuration(recipe.cook_minutes)}
          </span>
        </div>
      </div>
      {saved && <FavoriteButton recipe={saved} />}
    </article>
  );
}
