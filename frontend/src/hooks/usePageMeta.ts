import { useEffect } from "react";

/**
 * Lightweight per-route SEO metadata for a client-rendered SPA.
 * Public pages get unique titles/descriptions; private portals are noindex.
 */
export function usePageMeta(options: {
  title: string;
  description?: string;
  noIndex?: boolean;
  image?: string;
}) {
  const { title, description, noIndex = false, image } = options;

  useEffect(() => {
    document.title = title;

    const setMeta = (selector: string, attr: "name" | "property", key: string, content: string) => {
      let el = document.head.querySelector<HTMLMetaElement>(selector);
      if (!el) {
        el = document.createElement("meta");
        el.setAttribute(attr, key);
        document.head.appendChild(el);
      }
      el.setAttribute("content", content);
    };

    if (description) {
      setMeta('meta[name="description"]', "name", "description", description);
      setMeta('meta[property="og:description"]', "property", "og:description", description);
    }
    setMeta('meta[property="og:title"]', "property", "og:title", title);
    if (image) setMeta('meta[property="og:image"]', "property", "og:image", image);

    let robots = document.head.querySelector<HTMLMetaElement>('meta[name="robots"]');
    if (!robots) {
      robots = document.createElement("meta");
      robots.setAttribute("name", "robots");
      document.head.appendChild(robots);
    }
    robots.setAttribute("content", noIndex ? "noindex, nofollow" : "index, follow");
  }, [title, description, noIndex, image]);
}
