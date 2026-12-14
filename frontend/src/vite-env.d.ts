/// <reference types="vite/client" />

interface ImportMetaEnv {
  /**
   * Optional API origin. Leave unset to use same-origin /api/v1 through the
   * Vite proxy or a production reverse proxy.
   */
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
