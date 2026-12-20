// A fresh worker per page. Only our published verifier can run here.
// A ZIP is passed as bytes, never imported, extracted or interpolated into code.
async function prepare() {
  const base = new URL("./", self.location.href).href;
  importScripts(base + "pyodide.js");
  const [py, ...sources] = await Promise.all([
    loadPyodide({ indexURL: base }),
    ...["replay.py", "archive.py"].map(async (file) => {
      const response = await fetch(base + file);
      if (!response.ok) throw new Error("Missing verifier");
      return response.text();
    }),
  ]);
  py.runPython("__name__ = 'rowproof_browser'");
  for (const source of sources) py.runPython(source);
  self.onmessage = ({ data }) => {
    const raw = py.toPy(new Uint8Array(data));
    try {
      py.globals.set("archive_bytes", raw);
      self.postMessage(JSON.parse(py.runPython("check_archive(archive_bytes)")));
    } catch {
      self.postMessage({ status: "invalid" });
    } finally {
      py.globals.delete("archive_bytes");
      raw.destroy?.();
    }
  };
  self.postMessage({ status: "ready" });
}
prepare().catch(() => self.postMessage({ status: "unavailable" }));
