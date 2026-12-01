"""Upload catalogue images and replace SQLite paths with returned URLs."""
import os
import sqlite3
from pathlib import Path
import cloudinary
import cloudinary.uploader

ROOT = Path(__file__).resolve().parent
DB = ROOT / "side_b.db"
COLUMNS = [("artists", "image"), ("artists", "portrait"),
           ("artist_gallery", "image"), ("products", "image")]


def main():
    # read cloudinary credentials from environment variables
    cloudinary.config(
        cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
        api_key=os.environ["CLOUDINARY_API_KEY"],
        api_secret=os.environ["CLOUDINARY_API_SECRET"],
        secure=True
    )
    if not DB.is_file():
        raise SystemExit("Database not found. Initialise Side B first.")
    with sqlite3.connect(DB) as db:
        # collect unique local image paths from the catalogue
        paths = set()
        for table, column in COLUMNS:
            for (path,) in db.execute(f"SELECT DISTINCT {column} FROM {table}"):
                if path and not path.startswith("https://"):
                    paths.add(path)
        urls = {}
        for path in sorted(paths):
            relative = Path(path.lstrip("/"))
            image = (ROOT / "static" / relative).resolve()
            if not image.is_relative_to(ROOT / "static") or not image.is_file():
                print("Skipping missing or invalid image:", path)
                continue
            # preserve the original folder structure when uploading
            public_id = "side-b/" + relative.with_suffix("").as_posix()
            result = cloudinary.uploader.upload(
                str(image), public_id=public_id, overwrite=False,
                resource_type="image"
            )
            urls[path] = result["secure_url"]
            print("Uploaded:", path)
        # update all matching references in one database transaction
        for table, column in COLUMNS:
            for path, url in urls.items():
                db.execute(f"UPDATE {table} SET {column} = ? WHERE {column} = ?",
                           (url, path))
    print("Migrated", len(urls), "unique image paths.")


if __name__ == "__main__":
    main()
