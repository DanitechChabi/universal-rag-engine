// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Chaque essai referme ce qu'il a affiché : sans cela, un cadre ou une minuterie encore ouverts redessinent après la fin du
// fichier d'essais (« window is not defined », échec au hasard dans GitHub Actions).
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(cleanup);
