import { S3Client, PutObjectCommand } from "@aws-sdk/client-s3";

export const arvanClient = new S3Client({
  endpoint: process.env.ARVAN_ENDPOINT as string,
  region: process.env.ARVAN_REGION ?? "ir-central1",
  credentials: {
    accessKeyId: process.env.ARVAN_ACCESS_KEY ?? "",
    secretAccessKey: process.env.ARVAN_SECRET_KEY ?? "",
  },
  forcePathStyle: true,
});

export function isArvanConfigured(): boolean {
  return !!(
    process.env.ARVAN_ACCESS_KEY &&
    process.env.ARVAN_SECRET_KEY &&
    process.env.ARVAN_BUCKET &&
    process.env.ARVAN_ENDPOINT
  );
}

export async function uploadToArvan(
  buffer: Buffer,
  filename: string,
  contentType: string
): Promise<string> {
  const command = new PutObjectCommand({
    Bucket: process.env.ARVAN_BUCKET,
    Key: filename,
    Body: buffer,
    ContentType: contentType,
    ACL: "public-read",
  });

  await arvanClient.send(command);

  return `https://${process.env.ARVAN_BUCKET}.s3.ir-central1.arvanstorage.ir/${filename}`;
}
