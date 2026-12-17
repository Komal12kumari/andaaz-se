import type { ChatAnswer, Collection, DecisionInput, Job, PhotoComparison, Recipe, RecipeEdits, SavedRecipe, VideoFrame } from "@/types/recipe";
import { api, publicApi } from "./api";

/** UI code reaches recipe data through these interfaces (via hooks/use-recipes.ts), never through fetch. */
export interface RecipeRepository {
  samples(): Promise<Recipe[]>;
  list(options?: { deleted?: boolean }): Promise<SavedRecipe[]>;
  get(id: string): Promise<SavedRecipe>;
  create(input: NewRecipe): Promise<SavedRecipe>;
  update(id: string, edits: Partial<RecipeEdits>): Promise<SavedRecipe>;
  remove(id: string): Promise<null>;
  restore(id: string): Promise<SavedRecipe>;
  purge(id: string): Promise<null>;
  setFavorite(id: string, favorite: boolean): Promise<SavedRecipe>;
  setChecked(id: string, ingredient: string, checked: boolean): Promise<SavedRecipe>;
  clearChecked(id: string): Promise<SavedRecipe>;
  decide(id: string, interpretationId: string, decision: DecisionInput): Promise<SavedRecipe>;
  ask(id: string, question: string): Promise<ChatAnswer>;
  compare(id: string, step: number, photo: Blob): Promise<PhotoComparison>;
  /** Saves where guided cooking has got to. null clears it. */
  setCookingStep(id: string, step: number | null): Promise<SavedRecipe>;
  videoUrl(id: string): Promise<string>;
  frames(id: string): Promise<VideoFrame[]>;
}

export type NewRecipe = {
  upload_id: string;
  title: string;
  cook_name: string;
  cook_relation: string;
  language: string;
  cuisine: string;
  family_story: string;
  consent: true;
};

const at = (id: string) => `/recipes/${encodeURIComponent(id)}`;

export const recipes: RecipeRepository = {
  samples: () => publicApi("/samples"),
  list: ({ deleted = false } = {}) => api(`/recipes?deleted=${deleted}`),
  get: (id) => api(at(id)),
  create: (input) => api("/recipes", { method: "POST", body: input }),
  update: (id, edits) => api(at(id), { method: "PATCH", body: edits }),
  remove: (id) => api(at(id), { method: "DELETE" }),
  restore: (id) => api(at(id), { method: "PATCH", body: { deleted: false } }),
  purge: (id) => api(`${at(id)}?permanent=true`, { method: "DELETE" }),
  setFavorite: (id, favorite) => api(`${at(id)}/favorite`, { method: "POST", body: { favorite } }),
  setChecked: (id, ingredient, checked) => api(`${at(id)}/checklist`, { method: "POST", body: { ingredient, checked } }),
  clearChecked: (id) => api(`${at(id)}/checklist`, { method: "POST", body: { clear: true } }),
  decide: (id, interpretationId, decision) =>
    api(`${at(id)}/confirm-measurement`, { method: "POST", body: { interpretation_id: interpretationId, ...decision } }),
  ask: (id, question) => api(`${at(id)}/chat`, { method: "POST", body: { question }, timeoutMs: 60_000 }),
  compare: (id, step, photo) => api(`${at(id)}/compare?step=${step}`, { method: "POST", body: photo, timeoutMs: 60_000 }),
  setCookingStep: (id, step) => api(`${at(id)}/cooking`, { method: "POST", body: { step } }),
  videoUrl: async (id) => (await api<{ url: string }>(`${at(id)}/video`)).url,
  frames: (id) => api(`${at(id)}/frames`),
};

export interface JobRepository {
  list(): Promise<Job[]>;
  get(id: string): Promise<Job>;
  start(recipeId: string): Promise<Job>;
  retry(id: string): Promise<Job>;
}

export const jobs: JobRepository = {
  list: () => api("/jobs"),
  get: (id) => api(`/jobs/${encodeURIComponent(id)}`),
  start: (recipeId) => api("/jobs", { method: "POST", body: { recipe_id: recipeId } }),
  retry: (id) => api(`/jobs/${encodeURIComponent(id)}/retry`, { method: "POST" }),
};

export interface CollectionRepository {
  list(): Promise<Collection[]>;
  create(name: string): Promise<Collection>;
  remove(id: string): Promise<null>;
  setMember(id: string, recipeId: string, member: boolean): Promise<Collection>;
}

export const collections: CollectionRepository = {
  list: () => api("/collections"),
  create: (name) => api("/collections", { method: "POST", body: { name } }),
  remove: (id) => api(`/collections/${encodeURIComponent(id)}`, { method: "DELETE" }),
  setMember: (id, recipeId, member) =>
    api(`/collections/${encodeURIComponent(id)}/recipes/${encodeURIComponent(recipeId)}`, { method: member ? "PUT" : "DELETE" }),
};
