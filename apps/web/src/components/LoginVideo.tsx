import { useEffect, useRef, useState } from "react";

// Vidéos d'ambiance de l'écran de connexion : servies par le site (CSP « self »), sans son, en boucle,
// enchaînées avec un fondu. Les personnes qui réduisent les animations voient une image fixe.
const CLIPS = [
  { src: "/media/reunion.mp4", poster: "/media/reunion.jpg" },
  { src: "/media/poste.mp4", poster: "/media/poste.jpg" },
];

function reducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export function LoginVideo() {
  const [current, setCurrent] = useState(0);
  const refs = [useRef<HTMLVideoElement>(null), useRef<HTMLVideoElement>(null)];
  const still = reducedMotion();

  useEffect(() => {
    if (still) return;
    const video = refs[current].current;
    if (!video) return;
    video.currentTime = 0;
    void video.play().catch(() => undefined); // lecture automatique refusée : l'image fixe reste affichée
  }, [current, still]); // eslint-disable-line react-hooks/exhaustive-deps

  if (still) return <img className="login-video" src={CLIPS[0].poster} alt="" />;
  return (
    <>
      {CLIPS.map((clip, i) => (
        <video
          key={clip.src}
          ref={refs[i]}
          className={`login-video ${i === current ? "" : "hidden"}`}
          src={clip.src}
          poster={clip.poster}
          muted
          playsInline
          preload={i === 0 ? "auto" : "metadata"}
          autoPlay={i === 0}
          aria-hidden
          onEnded={() => setCurrent((i + 1) % CLIPS.length)}
        />
      ))}
    </>
  );
}
