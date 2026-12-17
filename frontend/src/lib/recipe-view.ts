import type { Ingredient, Recipe, SavedRecipe } from "@/types/recipe";

export type ResolvedIngredient = Ingredient & {
  /** Present once a family member has confirmed or corrected a related instruction. */
  family?: { value: string; about: string };
};

/** Overlays family decisions on the ingredient list. The original values are never replaced. */
export function resolveIngredients(recipe: SavedRecipe): ResolvedIngredient[] {
  return recipe.ingredients.map((ingredient) => {
    for (const item of recipe.interpretations) {
      const d = recipe.decisions[item.id];
      if (d && d.status !== "unknown" && item.ingredient_names.includes(ingredient.name)) {
        return { ...ingredient, family: { value: d.value, about: item.ingredient } };
      }
    }
    return ingredient;
  });
}

/** "Dadi, Savitri Devi", or just the name when no separate relation was given. */
export function cookLabel(cook: Recipe["cook"]): string {
  return cook.relation === cook.name ? cook.name : `${cook.relation}, ${cook.name}`;
}
