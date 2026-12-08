// Icônes en SVG intégré (aucune ressource externe, CSP stricte).
type P = { title?: string };
const svg = (d: string) =>
  function Icon({ title }: P) {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>
        {title && <title>{title}</title>}
        {/* pathLength : permet de retracer l'icône au clic (animation .clic). */}
        <path d={d} pathLength={1} />
      </svg>
    );
  };

export const IconChat = svg("M4 5h16v11H9l-5 4z");
export const IconDashboard = svg("M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-3H4zM14 7h6V4h-6z");
export const IconSources = svg("M4 7c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zm0 0v10c0 1.7 3.6 3 8 3s8-1.3 8-3V7M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3");
export const IconDocuments = svg("M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6");
export const IconAdmin = svg("M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12l2-1-2-4-2 .5-1.5-1L15 4h-4l-.5 2.5-1.5 1L7 7 5 11l2 1v0l-2 1 2 4 2-.5 1.5 1L11 20h4l.5-2.5 1.5-1 2 .5 2-4z");
export const IconLogout = svg("M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10");
export const IconTheme = svg("M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z");
export const IconSend = svg("M12 19V5M6 11l6-6 6 6");
export const IconMic = svg("M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3M9 21h6");
export const IconStop = svg("M8 8h8v8H8z");
export const IconCopy = svg("M9 9h11v11H9zM5 15H4V4h11v1");
export const IconOpen = svg("M14 4h6v6M20 4l-9 9M18 14v6H4V6h6");
export const IconPlus = svg("M12 5v14M5 12h14");
export const IconClip = svg("M20 11.5l-7.8 7.8a5 5 0 0 1-7.1-7.1l8.2-8.2a3.4 3.4 0 0 1 4.8 4.8l-8.1 8.1a1.7 1.7 0 0 1-2.4-2.4l7.4-7.4");
export const IconEdit = svg("M4 20h4L19 9l-4-4L4 16zM14 6l4 4");
export const IconTrash = svg("M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13M10 11v6M14 11v6");
export const IconAudit = svg("M6 3h9l4 4v14H6zM9 10h7M9 14h7M9 18h4");
export const IconDownload = svg("M12 4v11M7 10l5 5 5-5M5 20h14");
export const IconUpload = svg("M12 16V5M7 10l5-5 5 5M5 20h14");
export const IconSearch = svg("M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4");
export const IconMenu = svg("M4 7h16M4 12h16M4 17h16");
export const IconSidebar = svg("M4 5h16v14H4zM9 5v14");
export const IconCheck = svg("M5 12.5l4.5 4.5L19 7.5");
export const IconThumbUp = svg("M7 11v9H4v-9zM7 11l4-7a2 2 0 0 1 3 1.8L13.4 10H19a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 17.8 20H7");
export const IconThumbDown = svg("M17 13V4h3v9zM17 13l-4 7a2 2 0 0 1-3-1.8l.6-4.2H5a2 2 0 0 1-2-2.3l1.2-6A2 2 0 0 1 6.2 4H17");
export const IconQuestion = svg("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01");
export const IconLayers = svg("M12 3l9 5-9 5-9-5zM3 13l9 5 9-5");
export const IconCompare = svg("M4 4h6v16H4zM14 4h6v16h-6zM10 9h4M10 15h4");
export const IconClock = svg("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2");
export const IconTable = svg("M4 5h16v14H4zM4 10h16M4 15h16M10 5v14");
export const IconShield = svg("M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6zM9 12l2 2 4-4");
export const IconAnchor = svg("M12 8a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM12 8v13M5 13a7 7 0 0 0 14 0M8 11h8");
export const IconLock = svg("M6 11h12v10H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3");
export const IconAlert = svg("M12 4l9 16H3zM12 10v4M12 17h.01");
export const IconRefresh = svg("M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6");
export const IconFile = svg("M7 3h7l5 5v13H7zM14 3v5h5");
export const IconX = svg("M6 6l12 12M18 6L6 18");
export const IconChevron = svg("M7 10l5 5 5-5");
