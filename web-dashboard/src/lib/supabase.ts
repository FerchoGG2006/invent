import { createClient } from "@supabase/supabase-js";
import { url, key } from "./project";

export const supabase = createClient(url, key, {
  auth: { storageKey: "ronda-invent-auth", detectSessionInUrl: false }
});
