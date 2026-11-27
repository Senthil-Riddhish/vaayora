// Fails if the built bundle (dist/) contains a Supabase secret key or a service_role JWT.
// The anon/publishable key is allowed. Run after `npm run build`.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const DIST = fileURLToPath(new URL("../dist/", import.meta.url));
const SECRET_KEY = /sb_secret_[A-Za-z0-9_-]{16,}/;
const JWT = /eyJ[A-Za-z0-9_-]{8,}\.(eyJ[A-Za-z0-9_-]{8,})\.[A-Za-z0-9_-]{8,}/g;

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* files(path);
    else if (/\.(js|mjs|html|css|json|map)$/.test(name)) yield path;
  }
}

const problems = [];
for (const path of files(DIST)) {
  const text = readFileSync(path, "utf8");
  if (SECRET_KEY.test(text)) problems.push(`${path}: Supabase secret key`);
  for (const match of text.matchAll(JWT)) {
    try {
      const payload = JSON.parse(Buffer.from(match[1], "base64url").toString("utf8"));
      if (payload.role && payload.role !== "anon")
        problems.push(`${path}: JWT with role ${payload.role}`);
    } catch {
      // not a decodable JWT; ignore
    }
  }
}

if (problems.length) {
  console.error("Secret material found in the frontend bundle:\n" + problems.join("\n"));
  process.exit(1);
}
console.log("Bundle secret check passed.");
