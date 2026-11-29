// The Feature Designer webview's security settings, as pure functions so they are tested without VS Code.
// T-97 lane C2 (diagram library 6.7): visual diagrams are shown from their source files through <img> only; the
// content security policy is unchanged (images already come only from the webview's own resource origin or data:),
// and the one resource root added is the repository's designs/ folder (webview resources are read-only).
"use strict";
const path = require("path");

/** The content security policy of the view: no network, no inline or foreign scripts (nonce only), no plugins,
 *  images only from the webview's own resource origin (`cspSource`) and data: URIs. */
function contentSecurityPolicy(cspSource, nonce) {
  return [`default-src 'none'`, `img-src ${cspSource} data:`, `style-src ${cspSource} 'unsafe-inline'`,
          `font-src ${cspSource}`, `script-src 'nonce-${nonce}'`, `base-uri 'none'`, `form-action 'none'`].join("; ");
}

/** The folders the view may load files from: the extension's media and the three bundled libraries, and, when the
 *  document is in a repository, that repository's designs/ folder (for diagram images; nothing else of it). */
function resourceRoots(extensionPath, repositoryRoot) {
  const roots = [path.join(extensionPath, "media"),
                 ...["markdown-it", "dompurify", "mermaid"].map((m) => path.join(extensionPath, "node_modules", m, "dist"))];
  if (repositoryRoot) roots.push(path.join(repositoryRoot, "designs"));
  return roots;
}

module.exports = { contentSecurityPolicy, resourceRoots };
