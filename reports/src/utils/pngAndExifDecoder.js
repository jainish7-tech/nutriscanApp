/**
 * Pure-JS, zero-dependency PNG decoder (RFC 1950/1951 DEFLATE + filters 0..4)
 * and JPEG EXIF Orientation (1..8) parser + pixel transformer.
 *
 * Uses only standard TypedArrays (`Uint8Array` / `Uint16Array` / `Int32Array`)
 * so it executes identically in React Native Hermes and Node.js without Node built-ins.
 */

const PNG_SIG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

export const MAX_PNG_DECODE_PIXELS = 4096 * 4096;

export function detectImageFormat(bytes) {
  if (!bytes || bytes.length < 4) return "unknown";
  if (bytes.length >= 8 && PNG_SIG.every((b, idx) => bytes[idx] === b)) {
    return "png";
  }
  if (bytes[0] === 0xff && bytes[1] === 0xd8) {
    return "jpeg";
  }
  return "unknown";
}

function readU16BE(buf, off) {
  return ((buf[off] << 8) | buf[off + 1]) >>> 0;
}

function readU16LE(buf, off) {
  return (buf[off] | (buf[off + 1] << 8)) >>> 0;
}

function readU32BE(buf, off) {
  return (((buf[off] << 24) >>> 0) | (buf[off + 1] << 16) | (buf[off + 2] << 8) | buf[off + 3]) >>> 0;
}

function readU32LE(buf, off) {
  return (buf[off] | (buf[off + 1] << 8) | (buf[off + 2] << 16) | ((buf[off + 3] << 24) >>> 0)) >>> 0;
}

/**
 * Reads JPEG EXIF Orientation tag (0x0112) from APP1 header. Returns 1..8 (default 1).
 */
export function readJpegExifOrientation(bytes) {
  if (!bytes || bytes.length < 4 || bytes[0] !== 0xff || bytes[1] !== 0xd8) {
    return 1;
  }

  let pos = 2;
  const len = bytes.length;
  while (pos < len) {
    while (pos < len && bytes[pos] !== 0xff) pos += 1;
    while (pos < len && bytes[pos] === 0xff) pos += 1;
    if (pos >= len) break;

    const marker = bytes[pos++];
    if (marker === 0xda || marker === 0xd9 || marker === 0x00) break;
    if (marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) continue;
    if (pos + 2 > len) break;

    const segLen = readU16BE(bytes, pos);
    if (segLen < 2 || pos + segLen > len) break;

    if (
      marker === 0xe1 &&
      segLen >= 16 &&
      bytes[pos + 2] === 0x45 && // E
      bytes[pos + 3] === 0x78 && // x
      bytes[pos + 4] === 0x69 && // i
      bytes[pos + 5] === 0x66 && // f
      bytes[pos + 6] === 0x00 &&
      bytes[pos + 7] === 0x00
    ) {
      const tiffStart = pos + 8;
      if (tiffStart + 8 <= pos + segLen) {
        const endian1 = bytes[tiffStart];
        const endian2 = bytes[tiffStart + 1];
        const little = endian1 === 0x49 && endian2 === 0x49;
        const big = endian1 === 0x4d && endian2 === 0x4d;
        if (!little && !big) return 1;

        const r16 = little ? readU16LE : readU16BE;
        const r32 = little ? readU32LE : readU32BE;
        const ifdOffset = r32(bytes, tiffStart + 4);
        const ifdPos = tiffStart + ifdOffset;
        if (ifdPos + 2 <= pos + segLen) {
          const entries = r16(bytes, ifdPos);
          for (let i = 0; i < entries; i += 1) {
            const entryPos = ifdPos + 2 + i * 12;
            if (entryPos + 12 > pos + segLen) break;
            const tag = r16(bytes, entryPos);
            if (tag === 0x0112) {
              const orient = r16(bytes, entryPos + 8);
              return orient >= 1 && orient <= 8 ? orient : 1;
            }
          }
        }
      }
      return 1;
    }

    pos += segLen;
  }

  return 1;
}

/**
 * Applies EXIF orientation (1..8) matching Pillow `ImageOps.exif_transpose` / Glide.
 */
export function applyExifOrientationRgba(rgba, width, height, orientation = 1) {
  if (!rgba || orientation === 1 || orientation < 1 || orientation > 8) {
    return { rgba, width, height, orientationApplied: 1 };
  }

  const swapDims = orientation >= 5 && orientation <= 8;
  const outWidth = swapDims ? height : width;
  const outHeight = swapDims ? width : height;
  const out = new Uint8Array(outWidth * outHeight * 4);

  for (let dy = 0; dy < outHeight; dy += 1) {
    for (let dx = 0; dx < outWidth; dx += 1) {
      let sx;
      let sy;
      switch (orientation) {
        case 2: // Flip horizontal
          sx = width - 1 - dx;
          sy = dy;
          break;
        case 3: // Rotate 180
          sx = width - 1 - dx;
          sy = height - 1 - dy;
          break;
        case 4: // Flip vertical
          sx = dx;
          sy = height - 1 - dy;
          break;
        case 5: // Transpose
          sx = dy;
          sy = dx;
          break;
        case 6: // Rotate 90 CW
          sx = dy;
          sy = height - 1 - dx;
          break;
        case 7: // Transverse
          sx = width - 1 - dy;
          sy = height - 1 - dx;
          break;
        case 8: // Rotate 270 CW (90 CCW)
          sx = width - 1 - dy;
          sy = dx;
          break;
        default:
          sx = dx;
          sy = dy;
      }

      const sOff = (sy * width + sx) * 4;
      const dOff = (dy * outWidth + dx) * 4;
      out[dOff] = rgba[sOff];
      out[dOff + 1] = rgba[sOff + 1];
      out[dOff + 2] = rgba[sOff + 2];
      out[dOff + 3] = rgba[sOff + 3];
    }
  }

  return { rgba: out, width: outWidth, height: outHeight, orientationApplied: orientation };
}

// ---------- Compact RFC 1950 / 1951 DEFLATE Inflate ----------

const LEN_BASE = new Uint16Array([
  3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258
]);
const LEN_EXTRA = new Uint8Array([
  0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0
]);
const DIST_BASE = new Uint16Array([
  1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577
]);
const DIST_EXTRA = new Uint8Array([
  0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13
]);
const CL_ORDER = new Uint8Array([16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]);

function buildHuffmanTable(lengths, count) {
  let maxLen = 0;
  for (let i = 0; i < count; i += 1) {
    if (lengths[i] > maxLen) maxLen = lengths[i];
  }
  if (maxLen === 0) {
    return { counts: new Int32Array(1), symbols: new Int32Array(0), maxLen: 0 };
  }

  const counts = new Int32Array(maxLen + 1);
  for (let i = 0; i < count; i += 1) {
    counts[lengths[i]] += 1;
  }
  counts[0] = 0;

  const offsets = new Int32Array(maxLen + 1);
  let total = 0;
  for (let len = 1; len <= maxLen; len += 1) {
    offsets[len] = total;
    total += counts[len];
  }

  const symbols = new Int32Array(total);
  for (let sym = 0; sym < count; sym += 1) {
    const len = lengths[sym];
    if (len !== 0) {
      symbols[offsets[len]++] = sym;
    }
  }

  return { counts, symbols, maxLen };
}

const FIXED_LIT_TABLE = (() => {
  const lens = new Uint8Array(288);
  for (let i = 0; i <= 143; i += 1) lens[i] = 8;
  for (let i = 144; i <= 255; i += 1) lens[i] = 9;
  for (let i = 256; i <= 279; i += 1) lens[i] = 7;
  for (let i = 280; i <= 287; i += 1) lens[i] = 8;
  return buildHuffmanTable(lens, 288);
})();

const FIXED_DIST_TABLE = (() => {
  const lens = new Uint8Array(32);
  for (let i = 0; i < 32; i += 1) lens[i] = 5;
  return buildHuffmanTable(lens, 32);
})();

function inflateZlib(src, expectedOutLen) {
  if (src.length < 6) {
    throw new Error("Invalid zlib stream in PNG IDAT.");
  }
  const cmf = src[0];
  const flg = src[1];
  if ((cmf & 0x0f) !== 8 || ((cmf * 256 + flg) % 31) !== 0) {
    throw new Error("Unsupported or corrupt zlib header in PNG.");
  }
  let bytePos = 2 + (flg & 0x20 ? 4 : 0);
  let bitBuf = 0;
  let bitCount = 0;

  function ensureBits(n) {
    while (bitCount < n) {
      if (bytePos >= src.length) {
        throw new Error("Unexpected end of PNG DEFLATE stream.");
      }
      bitBuf |= src[bytePos++] << bitCount;
      bitCount += 8;
    }
  }

  function readBits(n) {
    if (n === 0) return 0;
    ensureBits(n);
    const val = bitBuf & ((1 << n) - 1);
    bitBuf >>>= n;
    bitCount -= n;
    return val;
  }

  function alignByte() {
    bitBuf = 0;
    bitCount = 0;
  }

  function decodeSym(table) {
    let code = 0;
    let first = 0;
    let index = 0;
    for (let len = 1; len <= table.maxLen; len += 1) {
      code |= readBits(1);
      const count = table.counts[len];
      if (code - count < first) {
        return table.symbols[index + (code - first)];
      }
      index += count;
      first += count;
      first <<= 1;
      code <<= 1;
    }
    throw new Error("Invalid Huffman symbol in PNG stream.");
  }

  let out = new Uint8Array(Math.max(256, expectedOutLen || 4096));
  let outPos = 0;

  function ensureOutCapacity(needed) {
    if (outPos + needed <= out.length) return;
    const nextCap = Math.max(out.length * 2, outPos + needed);
    const next = new Uint8Array(nextCap);
    next.set(out.subarray(0, outPos));
    out = next;
  }

  let bfinal = 0;
  while (!bfinal) {
    bfinal = readBits(1);
    const btype = readBits(2);

    if (btype === 0) {
      alignByte();
      if (bytePos + 4 > src.length) {
        throw new Error("Truncated uncompressed DEFLATE block in PNG.");
      }
      const len = readU16LE(src, bytePos);
      const nlen = readU16LE(src, bytePos + 2);
      bytePos += 4;
      if ((len ^ 0xffff) !== nlen || bytePos + len > src.length) {
        throw new Error("Corrupt uncompressed DEFLATE block in PNG.");
      }
      ensureOutCapacity(len);
      out.set(src.subarray(bytePos, bytePos + len), outPos);
      outPos += len;
      bytePos += len;
    } else if (btype === 1 || btype === 2) {
      let litTable = FIXED_LIT_TABLE;
      let distTable = FIXED_DIST_TABLE;

      if (btype === 2) {
        const hlit = readBits(5) + 257;
        const hdist = readBits(5) + 1;
        const hclen = readBits(4) + 4;
        const clLens = new Uint8Array(19);
        for (let i = 0; i < hclen; i += 1) {
          clLens[CL_ORDER[i]] = readBits(3);
        }
        const clTable = buildHuffmanTable(clLens, 19);
        const totalCodes = hlit + hdist;
        const allLens = new Uint8Array(totalCodes);
        let idx = 0;
        while (idx < totalCodes) {
          const sym = decodeSym(clTable);
          if (sym < 16) {
            allLens[idx++] = sym;
          } else {
            let repeat = 0;
            let fill = 0;
            if (sym === 16) {
              if (idx === 0) throw new Error("Invalid repeat code in PNG Huffman table.");
              fill = allLens[idx - 1];
              repeat = 3 + readBits(2);
            } else if (sym === 17) {
              repeat = 3 + readBits(3);
            } else {
              repeat = 11 + readBits(7);
            }
            while (repeat-- > 0 && idx < totalCodes) {
              allLens[idx++] = fill;
            }
          }
        }
        litTable = buildHuffmanTable(allLens.subarray(0, hlit), hlit);
        distTable = buildHuffmanTable(allLens.subarray(hlit, totalCodes), hdist);
      }

      while (true) {
        const sym = decodeSym(litTable);
        if (sym < 256) {
          ensureOutCapacity(1);
          out[outPos++] = sym;
        } else if (sym === 256) {
          break;
        } else {
          const lenIdx = sym - 257;
          if (lenIdx < 0 || lenIdx >= LEN_BASE.length) {
            throw new Error("Invalid DEFLATE match length code.");
          }
          const matchLen = LEN_BASE[lenIdx] + readBits(LEN_EXTRA[lenIdx]);
          const distSym = decodeSym(distTable);
          if (distSym < 0 || distSym >= DIST_BASE.length) {
            throw new Error("Invalid DEFLATE distance code.");
          }
          const dist = DIST_BASE[distSym] + readBits(DIST_EXTRA[distSym]);
          if (dist > outPos) {
            throw new Error("Invalid DEFLATE back-reference distance.");
          }
          ensureOutCapacity(matchLen);
          for (let k = 0; k < matchLen; k += 1) {
            out[outPos] = out[outPos - dist];
            outPos += 1;
          }
        }
      }
    } else {
      throw new Error("Reserved DEFLATE block type in PNG.");
    }
  }

  return out.subarray(0, outPos);
}

function paethPredictor(a, b, c) {
  const p = a + b - c;
  const pa = Math.abs(p - a);
  const pb = Math.abs(p - b);
  const pc = Math.abs(p - c);
  if (pa <= pb && pa <= pc) return a;
  if (pb <= pc) return b;
  return c;
}

/**
 * Decodes an 8-bit non-interlaced PNG buffer into RGBA pixels (`Uint8Array`).
 */
export function decodePngBytesToRgba(bytes) {
  if (detectImageFormat(bytes) !== "png") {
    throw new Error("Invalid PNG header signature.");
  }

  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  let interlace = 0;
  let plte = null;
  let trns = null;
  const idatChunks = [];
  let idatTotal = 0;

  let pos = 8;
  while (pos + 12 <= bytes.length) {
    const chunkLen = readU32BE(bytes, pos);
    const type = String.fromCharCode(bytes[pos + 4], bytes[pos + 5], bytes[pos + 6], bytes[pos + 7]);
    const dataStart = pos + 8;
    const dataEnd = dataStart + chunkLen;
    if (dataEnd + 4 > bytes.length) {
      throw new Error(`Truncated PNG chunk (${type}).`);
    }

    if (type === "IHDR") {
      if (chunkLen < 13) throw new Error("Invalid PNG IHDR chunk.");
      width = readU32BE(bytes, dataStart);
      height = readU32BE(bytes, dataStart + 4);
      bitDepth = bytes[dataStart + 8];
      colorType = bytes[dataStart + 9];
      const compression = bytes[dataStart + 10];
      const filter = bytes[dataStart + 11];
      interlace = bytes[dataStart + 12];
      if (width <= 0 || height <= 0 || width * height > MAX_PNG_DECODE_PIXELS) {
        throw new Error(`PNG dimensions (${width}x${height}) exceed safe limit.`);
      }
      if (compression !== 0 || filter !== 0) {
        throw new Error("Unsupported PNG compression/filter method.");
      }
      if (bitDepth !== 8 || interlace !== 0) {
        throw new Error(`Unsupported PNG bitDepth=${bitDepth} interlace=${interlace}.`);
      }
    } else if (type === "PLTE") {
      plte = bytes.subarray(dataStart, dataEnd);
    } else if (type === "tRNS") {
      trns = bytes.subarray(dataStart, dataEnd);
    } else if (type === "IDAT") {
      const part = bytes.subarray(dataStart, dataEnd);
      idatChunks.push(part);
      idatTotal += part.length;
    } else if (type === "IEND") {
      break;
    }

    pos = dataEnd + 4;
  }

  if (!width || !height || idatTotal === 0) {
    throw new Error("Missing IHDR or IDAT data in PNG.");
  }

  const channelsMap = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 };
  const bpp = channelsMap[colorType];
  if (!bpp) {
    throw new Error(`Unsupported PNG colorType=${colorType}.`);
  }

  const idat = new Uint8Array(idatTotal);
  let off = 0;
  for (const part of idatChunks) {
    idat.set(part, off);
    off += part.length;
  }

  const stride = width * bpp;
  const expectedRaw = (stride + 1) * height;
  const raw = inflateZlib(idat, expectedRaw);
  if (raw.length < expectedRaw) {
    throw new Error("Incomplete decompressed PNG scanline payload.");
  }

  const unfiltered = new Uint8Array(stride * height);
  for (let y = 0; y < height; y += 1) {
    const srcRow = y * (stride + 1);
    const dstRow = y * stride;
    const filterType = raw[srcRow];
    for (let x = 0; x < stride; x += 1) {
      const xVal = raw[srcRow + 1 + x];
      const a = x >= bpp ? unfiltered[dstRow + x - bpp] : 0;
      const b = y > 0 ? unfiltered[dstRow - stride + x] : 0;
      const c = y > 0 && x >= bpp ? unfiltered[dstRow - stride + x - bpp] : 0;
      let val;
      if (filterType === 0) val = xVal;
      else if (filterType === 1) val = (xVal + a) & 0xff;
      else if (filterType === 2) val = (xVal + b) & 0xff;
      else if (filterType === 3) val = (xVal + ((a + b) >> 1)) & 0xff;
      else if (filterType === 4) val = (xVal + paethPredictor(a, b, c)) & 0xff;
      else throw new Error(`Invalid PNG scanline filter type: ${filterType}`);
      unfiltered[dstRow + x] = val;
    }
  }

  const rgba = new Uint8Array(width * height * 4);
  const pixelCount = width * height;
  if (colorType === 6) {
    rgba.set(unfiltered);
  } else if (colorType === 2) {
    for (let i = 0; i < pixelCount; i += 1) {
      const s = i * 3;
      const d = i * 4;
      rgba[d] = unfiltered[s];
      rgba[d + 1] = unfiltered[s + 1];
      rgba[d + 2] = unfiltered[s + 2];
      rgba[d + 3] = 255;
    }
  } else if (colorType === 0) {
    for (let i = 0; i < pixelCount; i += 1) {
      const v = unfiltered[i];
      const d = i * 4;
      rgba[d] = v;
      rgba[d + 1] = v;
      rgba[d + 2] = v;
      rgba[d + 3] = 255;
    }
  } else if (colorType === 4) {
    for (let i = 0; i < pixelCount; i += 1) {
      const s = i * 2;
      const d = i * 4;
      const v = unfiltered[s];
      rgba[d] = v;
      rgba[d + 1] = v;
      rgba[d + 2] = v;
      rgba[d + 3] = unfiltered[s + 1];
    }
  } else if (colorType === 3) {
    if (!plte) throw new Error("Missing PLTE chunk for indexed PNG.");
    for (let i = 0; i < pixelCount; i += 1) {
      const pIdx = unfiltered[i];
      const pOff = pIdx * 3;
      const d = i * 4;
      rgba[d] = pOff < plte.length ? plte[pOff] : 0;
      rgba[d + 1] = pOff + 1 < plte.length ? plte[pOff + 1] : 0;
      rgba[d + 2] = pOff + 2 < plte.length ? plte[pOff + 2] : 0;
      rgba[d + 3] = trns && pIdx < trns.length ? trns[pIdx] : 255;
    }
  }

  return { rgba, width, height };
}
