// Vidéo d'ambiance de l'écran de connexion (choisie par l'éditeur) : servie par le site (CSP « self »),
// sans son, en boucle. Les personnes qui réduisent les animations voient une image fixe.
const CLIP = { src: "/media/clavier.mp4", poster: "/media/clavier.jpg" };

function reducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export function LoginVideo() {
  if (reducedMotion()) return <img className="login-video" src={CLIP.poster} alt="" />;
  return (
    <video
      className="login-video"
      src={CLIP.src}
      poster={CLIP.poster}
      muted
      loop
      playsInline
      autoPlay
      preload="auto"
      aria-hidden
    />
  );
}
