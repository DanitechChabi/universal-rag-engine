// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Conversation vocale mains libres (ADR-0036), dans un vrai Chromium : micro simulé par un fichier
// WAV (silence, voix, silence), vraie détection de fin de phrase, vrai /chat. Seule la transcription
// est simulée (elle passe par l'IA en ligne d'Archivexa, hors de l'environnement de test) ; la
// synthèse vocale est observée pour vérifier ce qui est lu.
import { readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

/** WAV mono 16 kHz : 1,5 s de silence, 2 s de « voix » (son modulé), puis silence. */
function micro(): string {
  const rate = 16_000;
  const n = rate * 12;
  const buf = Buffer.alloc(44 + n * 2);
  buf.write("RIFF", 0);
  buf.writeUInt32LE(36 + n * 2, 4);
  buf.write("WAVEfmt ", 8);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(rate, 24);
  buf.writeUInt32LE(rate * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write("data", 36);
  buf.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) {
    const t = i / rate;
    const voix = t >= 1.5 && t < 3.5 ? 0.35 * Math.sin(2 * Math.PI * 180 * t) * (0.6 + 0.4 * Math.sin(2 * Math.PI * 4 * t)) : 0;
    buf.writeInt16LE(Math.round((voix + (Math.random() - 0.5) * 0.002) * 32767), 44 + i * 2);
  }
  const path = join(tmpdir(), `ragoria-micro-${process.pid}.wav`);
  writeFileSync(path, buf);
  return path;
}

test.use({
  permissions: ["microphone"],
  launchOptions: {
    args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${micro()}%noloop`],
  },
});

type Info = { password: string; alice: string };
const info = (): Info => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));

test("conversation vocale : écoute, fin de phrase, question, lecture à voix haute, réécoute", async ({ page }) => {
  test.setTimeout(60_000);
  const envois: { type: string; taille: number; langue: string | null }[] = [];
  await page.route("**/api/v1/transcribe**", async (route) => {
    const req = route.request();
    if (req.method() === "GET") return route.fulfill({ json: { available: true, engine: "online", reason: null } });
    envois.push({ type: req.headers()["content-type"], taille: req.postDataBuffer()?.length ?? 0, langue: new URL(req.url()).searchParams.get("language") });
    return route.fulfill({ json: { text: "Quel est le loyer mensuel du bail ?", engine: "online" } });
  });
  const chats: { conversation_id: string | null }[] = [];
  page.on("request", (r) => r.url().endsWith("/api/v1/chat") && r.method() === "POST" && chats.push(r.postDataJSON()));
  // Synthèse vocale observée : chaque phrase lue est notée, puis terminée après 50 ms.
  await page.addInitScript(() => {
    const lu: string[] = [];
    (window as unknown as { __lu: string[] }).__lu = lu;
    const file: SpeechSynthesisUtterance[] = [];
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        getVoices: () => [],
        speaking: false,
        cancel: () => file.splice(0).forEach((u) => u.onerror?.(new Event("error") as SpeechSynthesisErrorEvent)),
        speak: (u: SpeechSynthesisUtterance) => {
          lu.push(u.text);
          file.push(u);
          setTimeout(() => {
            const i = file.indexOf(u);
            if (i >= 0) file.splice(i, 1) && u.onend?.(new Event("end") as SpeechSynthesisEvent);
          }, 50);
        },
      },
    });
    sessionStorage.setItem("ragoria-intro", "1");
  });

  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info().alice);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();

  await page.getByRole("button", { name: "Conversation vocale" }).click();
  // Information avant la première écoute.
  await expect(page.getByText("transcrite par l'IA en ligne d'Archivexa")).toBeVisible();
  await page.getByRole("button", { name: "Commencer" }).click();
  await expect(page.getByText("Je vous écoute…")).toBeVisible();

  // La fin de phrase est détectée seule ; la question dictée part par /chat et la réponse est lue.
  const reponse = page.locator(".msg-answer").last();
  await expect(reponse.locator(".answer-foot")).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".msg-user").last()).toContainText("Quel est le loyer mensuel du bail ?");
  expect(envois).toHaveLength(1);
  expect(envois[0].type).toMatch(/^audio\/(webm|ogg|mp4)/);
  expect(envois[0].taille).toBeGreaterThan(1000);
  expect(envois[0].langue).toBe("fr");

  await expect.poll(() => page.evaluate(() => (window as unknown as { __lu: string[] }).__lu.join(" "))).toMatch(/loyer/i);
  const lu = await page.evaluate(() => (window as unknown as { __lu: string[] }).__lu.join(" "));
  expect(lu).not.toMatch(/\[\d+\]|\*\*/); // ni références ni mise en forme

  // Réécoute après la lecture. Le micro simulé de Chromium rejoue son fichier à chaque écoute : la
  // question revient, et la conversation continue dans le même fil.
  await expect.poll(() => envois.length, { timeout: 20_000 }).toBeGreaterThanOrEqual(2);
  await expect(page.locator(".msg-answer .answer-foot")).toHaveCount(2, { timeout: 20_000 });
  const fils = chats.map((c) => c.conversation_id);
  expect(fils[0]).toBeNull();
  expect(fils[1]).toBeTruthy(); // la deuxième question vocale reste dans la conversation ouverte par la première
  expect(new Set(fils.slice(1)).size).toBe(1);

  // « Terminer » arrête tout : plus d'écoute, plus d'envoi.
  await page.getByRole("button", { name: "Terminer" }).click();
  await expect(page.locator(".voice-bar")).toHaveCount(0);
  const n = envois.length;
  await page.waitForTimeout(4000);
  expect(envois).toHaveLength(n);

  // L'information n'est plus redemandée ; « J'ai fini » avant d'avoir parlé n'envoie rien.
  await page.getByRole("button", { name: "Conversation vocale" }).click();
  await expect(page.getByText("transcrite par l'IA en ligne d'Archivexa")).toHaveCount(0);
  await expect(page.getByText("Je vous écoute…")).toBeVisible();
  await page.getByRole("button", { name: "J'ai fini" }).click();
  await expect(page.getByText("Je n'ai rien entendu")).toBeVisible();
  expect(envois).toHaveLength(n);
});
