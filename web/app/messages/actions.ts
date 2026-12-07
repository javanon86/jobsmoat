"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getViewer, loginHref, safeNext } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";

export type MessageState = { ok: boolean; message: string } | null;

/** Send a message in an application thread. Row-level security makes sure only the applicant
 *  and the employer who posted the job can write here. */
export async function sendMessage(_prev: MessageState, form: FormData): Promise<MessageState> {
  const back = safeNext(form.get("back"), "/messages");
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref(back));
  const applicationId = Number(form.get("application_id"));
  const body = String(form.get("body") || "").trim().slice(0, 4000);
  if (!body) return { ok: false, message: "Write a message first." };
  const db = (await supabaseForUser())!;
  const { error } = await db.from("application_messages").insert({ application_id: applicationId, sender_id: viewer.id, body });
  if (error) {
    console.error("send message failed", error.message);
    return { ok: false, message: "Couldn't send. Please try again." };
  }
  revalidatePath(back);
  return { ok: true, message: "Sent." };
}
