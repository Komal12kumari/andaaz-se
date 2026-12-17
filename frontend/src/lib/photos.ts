import credits from "./photo-credits.json";

export type PhotoCredit = (typeof credits)[keyof typeof credits];

export const photoCredits = Object.values(credits);

export function photoFor(art: string): PhotoCredit | null {
  return (credits as Record<string, PhotoCredit | undefined>)[art] ?? null;
}
