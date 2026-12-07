// Supabase settings, accepting the names Supabase's "Connect" panel suggests too.
const clean = (v?: string) => v?.trim().replace(/^["']|["']$/g, "").replace(/\/+$/, "") || undefined;

export function supabaseUrl(): string | undefined {
  return clean(process.env.SUPABASE_URL || process.env.NEXT_PUBLIC_SUPABASE_URL);
}

export function supabaseKey(): string | undefined {
  return clean(
    process.env.SUPABASE_ANON_KEY ||
      process.env.SUPABASE_PUBLISHABLE_KEY ||
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ||
      process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ||
      process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_DEFAULT_KEY,
  );
}
