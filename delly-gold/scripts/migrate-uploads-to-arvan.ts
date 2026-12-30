import { PrismaClient } from "@prisma/client";
import fs from "node:fs/promises";
import path from "node:path";
import { uploadToArvan, isArvanConfigured } from "../src/lib/arvan-storage";

const prisma = new PrismaClient();

const UPLOAD_DIR =
  process.env.UPLOAD_DIR ?? path.join(process.cwd(), "public", "uploads");

async function main() {
  if (!isArvanConfigured()) {
    console.error("ArvanCloud not configured");
    process.exit(1);
  }

  let uploaded = 0;
  let skipped = 0;
  let failed = 0;

  let files: string[];
  try {
    files = await fs.readdir(UPLOAD_DIR);
  } catch {
    console.error(`Cannot read UPLOAD_DIR: ${UPLOAD_DIR}`);
    process.exit(1);
  }

  for (const filename of files) {
    const localUrl = `/api/uploads/${filename}`;
    const arvanUrl = `https://${process.env.ARVAN_BUCKET}.s3.ir-central1.arvanstorage.ir/${filename}`;

    // Determine content type from extension
    const ext = filename.split(".").pop()?.toLowerCase() ?? "jpg";
    const MIME: Record<string, string> = {
      jpg: "image/jpeg",
      jpeg: "image/jpeg",
      png: "image/png",
      webp: "image/webp",
      gif: "image/gif",
      svg: "image/svg+xml",
      mp4: "video/mp4",
      webm: "video/webm",
      ogv: "video/ogg",
      mov: "video/quicktime",
    };
    const contentType = MIME[ext] ?? "application/octet-stream";

    // Check if already migrated: look for arvanUrl in any Product.images or Category.image
    const alreadyInProduct = await prisma.product.findFirst({
      where: { images: { contains: arvanUrl } },
    });
    const alreadyInCategory = await prisma.category.findFirst({
      where: { image: arvanUrl },
    });

    if (alreadyInProduct || alreadyInCategory) {
      console.log(`Skipping (already migrated): ${filename}`);
      skipped++;
      continue;
    }

    try {
      const buffer = await fs.readFile(path.join(UPLOAD_DIR, filename));
      await uploadToArvan(buffer, filename, contentType);

      // Update Product rows: images is a JSON string array
      const products = await prisma.product.findMany({
        where: { images: { contains: localUrl } },
      });
      for (const product of products) {
        const updated = product.images.split(localUrl).join(arvanUrl);
        await prisma.product.update({
          where: { id: product.id },
          data: { images: updated },
        });
      }

      // Update Category rows: image is a plain string
      const categories = await prisma.category.findMany({
        where: { image: localUrl },
      });
      for (const category of categories) {
        await prisma.category.update({
          where: { id: category.id },
          data: { image: arvanUrl },
        });
      }

      console.log(`Uploaded: ${filename} -> ${arvanUrl}`);
      uploaded++;
    } catch (err) {
      console.error(`Failed: ${filename}`, err);
      failed++;
    }
  }

  console.log(`\nDone. Uploaded: ${uploaded}, Skipped: ${skipped}, Failed: ${failed}`);
}

main()
  .catch((err) => {
    console.error(err);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());
