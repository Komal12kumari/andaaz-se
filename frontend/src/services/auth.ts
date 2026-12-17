import { publicApi, startSession } from "./api";

export const accounts = {
  async signIn(email: string, password: string) {
    const { token } = await publicApi<{ token: string }>("/auth/sign-in", { email, password });
    startSession(token);
  },
  signUp: (name: string, email: string, password: string) => publicApi<null>("/auth/sign-up", { name, email, password }),
  confirm: (email: string, code: string) => publicApi<null>("/auth/confirm", { email, code }),
  forgot: (email: string) => publicApi<null>("/auth/forgot", { email }),
  reset: (email: string, code: string, password: string) => publicApi<null>("/auth/reset", { email, code, password }),
};
