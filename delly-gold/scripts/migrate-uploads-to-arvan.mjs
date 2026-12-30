/**
 * Migration script: upload local files to ArvanCloud and update DB URLs.
 * Run with: node scripts/migrate-uploads-to-arvan.mjs
 * Requires env vars: ARVAN_ACCESS_KEY, ARVAN_SECRET_KEY, ARVAN_BUCKET, ARVAN_ENDPOINT, DATABASE_URL
 */

import { S3Client, PutObjectCommand } from "@aws-sdk/client-s3";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

// Load .env
try {
  const dotenv = require("dotenv");
  dotenv.config();
} catch {
  // dotenv not available, rely on env vars already set
}

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const ARVAN_ACCESS_KEY = process.env.ARVAN_ACCESS_KEY;
const ARVAN_SECRET_KEY = process.env.ARVAN_SECRET_KEY;
const ARVAN_BUCKET     = process.env.ARVAN_BUCKET;
const ARVAN_ENDPOINT   = process.env.ARVAN_ENDPOINT;

// DB path from DATABASE_URL e.g. "file:/app/data/delly-gold.db" or "file:./prisma/dev.db"
const dbUrl = process.env.DATABASE_URL ?? "file:./data/delly-gold.db";
const dbPath = dbUrl.replace(/^file:/, "").replace(/^\.\//, "");
const DB_PATH = path.isAbsolute(dbPath)
  ? dbPath
  : path.join(__dirname, "..", dbPath);

const UPLOAD_DIR = process.env.UPLOAD_DIR ?? path.join(__dirname, "..", "public", "uploads");

if (!ARVAN_ACCESS_KEY || !ARVAN_SECRET_KEY || !ARVAN_BUCKET || !ARVAN_ENDPOINT) {
  console.error("Missing ArvanCloud env vars: ARVAN_ACCESS_KEY, ARVAN_SECRET_KEY, ARVAN_BUCKET, ARVAN_ENDPOINT");
  process.exit(1);
}

const s3 = new S3Client({
  endpoint: ARVAN_ENDPOINT,
  region: "ir-central1",
  credentials: { accessKeyId: ARVAN_ACCESS_KEY, secretAccessKey: ARVAN_SECRET_KEY },
  forcePathStyle: true,
});

const MIME = {
  jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png",
  webp: "image/webp", gif: "image/gif", svg: "image/svg+xml",
  mp4: "video/mp4", webm: "video/webm", ogv: "video/ogg", mov: "video/quicktime",
};

async function uploadToArvan(buffer, filename, contentType) {
  await s3.send(new PutObjectCommand({
    Bucket: ARVAN_BUCKET,
    Key: filename,
    Body: buffer,
    ContentType: contentType,
    ACL: "public-read",
  }));
  return `https://${ARVAN_BUCKET}.s3.ir-central1.arvanstorage.ir/${filename}`;
}

async function main() {
  // Open SQLite DB using better-sqlite3 (bundled with the project via prisma deps)
  let Database;
  try {
    Database = require("better-sqlite3");
  } catch {
    // fallback: try the one inside node_modules
    Database = require(path.join(__dirname, "..", "node_modules", "better-sqlite3"));
  }

  console.log(`DB path: ${DB_PATH}`);
  console.log(`Upload dir: ${UPLOAD_DIR}\n`);

  const db = new Database(DB_PATH);

  let files;
  try {
    files = await fs.readdir(UPLOAD_DIR);
  } catch {
    console.error(`Cannot read UPLOAD_DIR: ${UPLOAD_DIR}`);
    process.exit(1);
  }

  // Filter out non-media files
  files = files.filter(f => /\.(jpg|jpeg|png|webp|gif|svg|mp4|webm|ogv|mov)$/i.test(f));
  console.log(`Found ${files.length} media file(s)\n`);

  let uploaded = 0, skipped = 0, failed = 0;

  for (const filename of files) {
    const localUrl = `/api/uploads/${filename}`;
    const arvanUrl = `https://${ARVAN_BUCKET}.s3.ir-central1.arvanstorage.ir/${filename}`;
    const ext = filename.split(".").pop()?.toLowerCase() ?? "jpg";
    const contentType = MIME[ext] ?? "application/octet-stream";

    // Skip if already migrated
    const alreadyProduct  = db.prepare("SELECT id FROM products WHERE images LIKE ?").get(`%${arvanUrl}%`);
    const alreadyCategory = db.prepare("SELECT id FROM categories WHERE image = ?").get(arvanUrl);
    if (alreadyProduct || alreadyCategory) {
      console.log(`  SKIP  ${filename} (already migrated)`);
      skipped++;
      continue;
    }

    try {
      const buffer = await fs.readFile(path.join(UPLOAD_DIR, filename));
      await uploadToArvan(buffer, filename, contentType);

      // Update products.images (JSON string — simple string replace)
      const products = db.prepare("SELECT id, images FROM products WHERE images LIKE ?").all(`%${localUrl}%`);
      for (const p of products) {
        const updated = p.images.split(localUrl).join(arvanUrl);
        db.prepare("UPDATE products SET images = ? WHERE id = ?").run(updated, p.id);
      }

      // Update categories.image
      db.prepare("UPDATE categories SET image = ? WHERE image = ?").run(arvanUrl, localUrl);

      console.log(`  UP    ${filename}`);
      uploaded++;
    } catch (err) {
      console.error(`  FAIL  ${filename}: ${err.message}`);
      failed++;
    }
  }

  db.close();
  console.log(`\nDone. Uploaded: ${uploaded}  Skipped: ${skipped}  Failed: ${failed}`);
}

main().catch(err => { console.error(err); process.exit(1); });
