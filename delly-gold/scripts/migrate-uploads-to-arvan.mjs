/**
 * Migration script: upload local files to ArvanCloud and update DB URLs.
 * Run with: node scripts/migrate-uploads-to-arvan.mjs
 * Requires env vars: ARVAN_ACCESS_KEY, ARVAN_SECRET_KEY, ARVAN_BUCKET, ARVAN_ENDPOINT, DATABASE_URL
 */

import { S3Client, PutObjectCommand } from "@aws-sdk/client-s3";
import pkg from "@prisma/client";
const { PrismaClient } = pkg;
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

// Load .env manually if dotenv is available
try {
  const require = createRequire(import.meta.url);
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
const UPLOAD_DIR       = process.env.UPLOAD_DIR ?? path.join(__dirname, "..", "public", "uploads");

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

const prisma = new PrismaClient();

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
  let files;
  try {
    files = await fs.readdir(UPLOAD_DIR);
  } catch {
    console.error(`Cannot read UPLOAD_DIR: ${UPLOAD_DIR}`);
    process.exit(1);
  }

  console.log(`Found ${files.length} file(s) in ${UPLOAD_DIR}\n`);

  let uploaded = 0, skipped = 0, failed = 0;

  for (const filename of files) {
    const localUrl  = `/api/uploads/${filename}`;
    const arvanUrl  = `https://${ARVAN_BUCKET}.s3.ir-central1.arvanstorage.ir/${filename}`;
    const ext       = filename.split(".").pop()?.toLowerCase() ?? "jpg";
    const contentType = MIME[ext] ?? "application/octet-stream";

    // Skip if already migrated in DB
    const alreadyProduct  = await prisma.product.findFirst({ where: { images: { contains: arvanUrl } } });
    const alreadyCategory = await prisma.category.findFirst({ where: { image: arvanUrl } });
    if (alreadyProduct || alreadyCategory) {
      console.log(`  SKIP  ${filename} (already migrated)`);
      skipped++;
      continue;
    }

    try {
      const buffer = await fs.readFile(path.join(UPLOAD_DIR, filename));
      await uploadToArvan(buffer, filename, contentType);

      // Update Product.images (JSON string array — simple string replace)
      const products = await prisma.product.findMany({ where: { images: { contains: localUrl } } });
      for (const p of products) {
        await prisma.product.update({
          where: { id: p.id },
          data: { images: p.images.split(localUrl).join(arvanUrl) },
        });
      }

      // Update Category.image (plain string)
      const categories = await prisma.category.findMany({ where: { image: localUrl } });
      for (const c of categories) {
        await prisma.category.update({ where: { id: c.id }, data: { image: arvanUrl } });
      }

      console.log(`  UP    ${filename} -> ${arvanUrl}`);
      uploaded++;
    } catch (err) {
      console.error(`  FAIL  ${filename}:`, err.message);
      failed++;
    }
  }

  console.log(`\nDone. Uploaded: ${uploaded}  Skipped: ${skipped}  Failed: ${failed}`);
}

main()
  .catch(err => { console.error(err); process.exit(1); })
  .finally(() => prisma.$disconnect());
