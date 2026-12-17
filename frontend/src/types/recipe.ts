// Mirrors backend/app/models/recipe.py
export type Confidence = "low" | "medium" | "high";
export type QuantitySource = "spoken" | "observed" | "inferred" | "unknown";

export interface Ingredient {
  name: string;
  name_hi?: string | null;
  quantity: string | null;
  source: QuantitySource;
  requires_confirmation: boolean;
}

export interface Step {
  order: number;
  instruction: string;
  start_s: number;
  end_s: number;
  spoken: { hinglish: string; hindi: string; english: string };
  observed?: string | null;
  inferred?: string | null;
  checkpoint?: string | null;
  tip?: string | null;
  timer_minutes?: number | null;
}

export interface Interpretation {
  id: string;
  kind: "quantity" | "cue";
  phrase: string;
  step_order: number | null;
  ingredient_names: string[];
  ingredient: string;
  original_instruction: string;
  original_hindi: string;
  translation_en: string;
  timestamp: number;
  window_start: number;
  window_end: number;
  estimated_quantity: string | null;
  confidence: Confidence;
  requires_confirmation: boolean;
  evidence: string[];
  reasoning_summary: string;
  evidence_frames: string[];
  /** What the same words yield without the video. */
  transcript_only: { understanding: string } | null;
  question: string | null;
  measurement_withheld: boolean;
}

export interface Recipe {
  id: string;
  title: string;
  title_hi?: string | null;
  is_demo: boolean;
  cook: { name: string; relation: string };
  cuisine: string;
  language: string;
  art: string;
  summary: string;
  family_story?: string | null;
  prep_minutes?: number | null;
  cook_minutes?: number | null;
  servings?: number | null;
  ingredients: Ingredient[];
  steps: Step[];
  interpretations: Interpretation[];
}

// Mirrors backend/app/models/api.py

export type Decision =
  | { status: "confirmed" | "corrected"; value: string }
  | { status: "unknown"; value: null };

/** null removes an existing decision. For "confirmed" the server supplies the value. */
export type DecisionInput =
  | { status: "confirmed" | "unknown" | null }
  | { status: "corrected"; value: string };

/** A recipe as owned by the current user: the recipe itself plus everything they have done with it. */
export interface SavedRecipe extends Recipe {
  status: "draft" | "ready";
  favorite: boolean;
  decisions: Record<string, Decision>;
  checked: string[];
  has_video: boolean;
  /** Where this person got to in guided cooking. null when they aren't partway through. */
  cooking_step: number | null;
  created_at: string;
  deleted_at: string | null;
}

export type RecipeEdits = { title: string; summary: string; family_story: string };

/** A frame extracted from the recipe's video. `url` is signed and expires. */
export interface VideoFrame {
  id: string;
  t: number;
  url: string;
}

export interface Collection {
  id: string;
  name: string;
  recipe_ids: string[];
}

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "blocked";
export type StageStatus = "pending" | "running" | "done" | "failed" | "unavailable";

export interface Job {
  id: string;
  recipe_id: string;
  recipe_title: string;
  status: JobStatus;
  stages: { key: string; status: StageStatus }[];
  error: { code: string; message: string } | null;
  attempt: number;
  created_at: string;
  updated_at: string;
}

export interface ChatAnswer {
  text: string;
  step_orders: number[];
  engine: string;
}

export interface PhotoComparison {
  verdict: "looks_similar" | "looks_different" | "cannot_tell";
  similar: string[];
  different: string[];
  suggestion: string | null;
}
