"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "@/services/api";
import { getHealth } from "@/services/health";
import { collections, jobs, recipes } from "@/services/recipes";
import type { DecisionInput, Job, RecipeEdits, SavedRecipe } from "@/types/recipe";

const keys = {
  samples: ["samples"] as const,
  recipes: ["recipes"] as const,
  list: (deleted: boolean) => ["recipes", "list", { deleted }] as const,
  recipe: (id: string) => ["recipes", "detail", id] as const,
  video: (id: string) => ["recipes", "video", id] as const,
  jobs: ["jobs"] as const,
  job: (id: string) => ["jobs", id] as const,
  collections: ["collections"] as const,
};

/** Retrying can help with a dropped connection, but not with a 404 or a validation error. */
const retry = (count: number, error: Error) => !(error instanceof ApiError && error.status > 0) && count < 1;

export const useSamples = () => useQuery({ queryKey: keys.samples, queryFn: recipes.samples, staleTime: Infinity, retry });

export const useRecipes = (deleted = false) =>
  useQuery({ queryKey: keys.list(deleted), queryFn: () => recipes.list({ deleted }), retry });

export const useRecipe = (id: string) => useQuery({ queryKey: keys.recipe(id), queryFn: () => recipes.get(id), retry });

export const useVideoUrl = (id: string, enabled: boolean) =>
  // Signed URLs last an hour; refresh well before that. A changing src would restart playback, so no focus refetch.
  useQuery({ queryKey: keys.video(id), queryFn: () => recipes.videoUrl(id), enabled, staleTime: 45 * 60_000, refetchOnWindowFocus: false, retry });

/** Frames extracted from the recipe's video. Pass a changing `revision` to refetch as processing adds more. */
export const useFrames = (id: string, enabled: boolean, revision = 0) =>
  useQuery({
    queryKey: ["recipes", "frames", id, revision],
    queryFn: () => recipes.frames(id),
    enabled,
    staleTime: 45 * 60_000,
    placeholderData: (previous) => previous,
    retry,
  });

export const useHealth = () => useQuery({ queryKey: ["health-capabilities"], queryFn: getHealth, staleTime: 30_000, retry });

/** Mutations on a single recipe. Each resolves with the server's copy, which replaces the cached one. */
export function useRecipeActions(id: string) {
  const client = useQueryClient();
  const saved = (recipe: SavedRecipe) => {
    client.setQueryData(keys.recipe(id), recipe);
    void client.invalidateQueries({ queryKey: keys.list(false) });
  };
  const scope = { id: `recipe:${id}` }; // run one at a time, in order

  return {
    update: useMutation({ scope, mutationFn: (edits: Partial<RecipeEdits>) => recipes.update(id, edits), onSuccess: saved }),
    favorite: useMutation({ scope, mutationFn: (value: boolean) => recipes.setFavorite(id, value), onSuccess: saved }),
    check: useMutation({
      scope,
      mutationFn: (v: { ingredient: string; checked: boolean }) => recipes.setChecked(id, v.ingredient, v.checked),
      onSuccess: saved,
    }),
    clearChecked: useMutation({ scope, mutationFn: () => recipes.clearChecked(id), onSuccess: saved }),
    decide: useMutation({
      scope,
      mutationFn: (v: { interpretationId: string; decision: DecisionInput }) => recipes.decide(id, v.interpretationId, v.decision),
      onSuccess: saved,
    }),
    cookingStep: useMutation({ scope, mutationFn: (step: number | null) => recipes.setCookingStep(id, step), onSuccess: saved }),
    remove: useMutation({
      scope,
      mutationFn: () => recipes.remove(id),
      onSuccess: () => {
        void client.invalidateQueries({ queryKey: keys.recipes });
        void client.invalidateQueries({ queryKey: keys.jobs });
        void client.invalidateQueries({ queryKey: keys.collections });
      },
    }),
  };
}

export function useBinActions() {
  const client = useQueryClient();
  const refresh = () => {
    void client.invalidateQueries({ queryKey: keys.recipes });
    void client.invalidateQueries({ queryKey: keys.jobs });
    void client.invalidateQueries({ queryKey: keys.collections });
  };
  return {
    restore: useMutation({ mutationFn: recipes.restore, onSuccess: refresh }),
    purge: useMutation({ mutationFn: recipes.purge, onSuccess: refresh }),
  };
}

const isActive = (job: Job) => job.status === "queued" || job.status === "running";

export const useJobs = () =>
  useQuery({
    queryKey: keys.jobs,
    queryFn: jobs.list,
    retry,
    refetchInterval: (query) => (query.state.data?.some(isActive) ? 2000 : false),
  });

export const useJob = (id: string) =>
  useQuery({
    queryKey: keys.job(id),
    queryFn: () => jobs.get(id),
    retry,
    refetchInterval: (query) => (query.state.data && isActive(query.state.data) ? 1000 : false),
  });

export function useStartJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: jobs.start,
    onSuccess: (job) => {
      client.setQueryData(keys.job(job.id), job);
      void client.invalidateQueries({ queryKey: keys.jobs, exact: true });
    },
  });
}

export function useRetryJob(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => jobs.retry(id),
    onSuccess: (job) => {
      client.setQueryData(keys.job(id), job);
      void client.invalidateQueries({ queryKey: keys.jobs, exact: true });
    },
  });
}

export const useCollections = () => useQuery({ queryKey: keys.collections, queryFn: collections.list, retry });

export function useCollectionActions() {
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: keys.collections });
  const scope = { id: "collections" };
  return {
    create: useMutation({ scope, mutationFn: collections.create, onSuccess: refresh }),
    remove: useMutation({ scope, mutationFn: collections.remove, onSuccess: refresh }),
    setMember: useMutation({
      scope,
      mutationFn: (v: { id: string; recipeId: string; member: boolean }) => collections.setMember(v.id, v.recipeId, v.member),
      onSuccess: refresh,
    }),
  };
}
