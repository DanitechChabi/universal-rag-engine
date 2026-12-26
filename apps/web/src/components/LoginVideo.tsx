// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Vidéo d'ambiance de l'écran de connexion (choisie par l'éditeur) : servie par le site (CSP « self »),
// sans son, en boucle. Version légère sur téléphone ; image fixe si l'utilisateur réduit les animations,
// économise ses données ou a une connexion lente.
const FULL = { src: "/media/clavier.mp4", poster: "/media/clavier.jpg" };
const SMALL = { src: "/media/clavier-m.mp4", poster: "/media/clavier-m.jpg" };

function matches(query: string): boolean {
  try {
    return window.matchMedia(query).matches;
  } catch {
    return false;
  }
}

function lightMode(): boolean {
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
  return Boolean(conn?.saveData) || /(^|-)(2g|3g)$/.test(conn?.effectiveType ?? "");
}

export function LoginVideo() {
  const clip = matches("(max-width: 760px)") ? SMALL : FULL;
  if (matches("(prefers-reduced-motion: reduce)") || lightMode())
    return <img className="login-video" src={clip.poster} alt="" />;
  return (
    <video
      className="login-video"
      src={clip.src}
      poster={clip.poster}
      muted
      loop
      playsInline
      autoPlay
      preload="metadata"
      aria-hidden
    />
  );
}
