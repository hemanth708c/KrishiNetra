import { ImageUp, Trash2 } from "lucide-react";
import { useEffect, useState, type ChangeEvent } from "react";

import { AlertBanner, Button } from "./ui";

const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MAX_BYTES = 5 * 1024 * 1024;

export function ImageUploader({
  file,
  onChange,
}: {
  file: File | null;
  onChange: (file: File | null) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => {
      URL.revokeObjectURL(url);
    };
  }, [file]);

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = event.target.files?.[0] ?? null;
    if (!selected) {
      onChange(null);
      setError(null);
      return;
    }
    if (!ALLOWED_TYPES.has(selected.type)) {
      setError("Unsupported file type. Please choose a JPEG, PNG, or WebP photograph.");
      onChange(null);
      return;
    }
    if (selected.size > MAX_BYTES) {
      setError("File exceeds the 5 MB upload limit.");
      onChange(null);
      return;
    }
    setError(null);
    onChange(selected);
  };

  return (
    <div className="space-y-4">
      <label
        htmlFor="crop-image-upload"
        className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-[#a78b71]/40 bg-white/[0.02] p-8 text-center transition-all hover:border-[#e8d5b7]/70 hover:bg-[#a78b71]/[0.06]"
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[#a78b71]/35 bg-[#a78b71]/15 text-[#e8d5b7]">
          <ImageUp className="h-5 w-5" />
        </div>
        <p className="mt-4 text-sm font-medium text-[#f5f5f5]">
          {file ? file.name : "Upload a clear photograph of the affected leaf"}
        </p>
        <p className="mt-1 text-xs text-[#a1a1aa]">
          JPEG, PNG, or WebP · Maximum 5 MB · Stored privately under your account
        </p>
        <input
          id="crop-image-upload"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          onChange={handleFileChange}
        />
      </label>

      {error && <AlertBanner tone="error" message={error} />}

      {previewUrl && file && (
        <div className="kn-glass-gold rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-medium text-[#c9b8a0]">
              Preview · {Math.round(file.size / 1024)} KB
            </p>
            <Button variant="ghost" size="sm" onClick={() => onChange(null)}>
              <Trash2 className="h-3.5 w-3.5" />
              Remove
            </Button>
          </div>
          <img
            src={previewUrl}
            alt="Selected crop leaf preview"
            className="max-h-72 w-full rounded-xl object-contain bg-[#0a0a0a]"
          />
        </div>
      )}
    </div>
  );
}
