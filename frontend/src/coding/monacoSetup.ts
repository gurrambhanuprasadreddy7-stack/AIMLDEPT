/**
 * Self-hosted Monaco Editor configuration.
 *
 * @monaco-editor/react normally downloads Monaco (JavaScript and CSS) from a
 * public CDN. We bundle the editor, its styles, and its web worker locally so
 * examinations work without any external runtime requests.
 */
import { loader } from "@monaco-editor/react";
import * as monaco from "monaco-editor/editor/editor.api";
// Only the three examination languages are registered, keeping the local
// editor bundle and worker assets limited to what students actually use.
import "monaco-editor/languages/definitions/cpp/register";
import "monaco-editor/languages/definitions/python/register";
import "monaco-editor/languages/definitions/java/register";
import EditorWorker from "monaco-editor/editor/editor.worker.js?worker";

(self as unknown as { MonacoEnvironment: { getWorker: () => Worker } }).MonacoEnvironment = {
  getWorker: () => new EditorWorker()
};

loader.config({ monaco });
