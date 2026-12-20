import SpriteKit

/// A raw pixel buffer (0xAARRGGBB, premultiplied, row 0 at the top) for fast per-pixel painting.
struct PixelCanvas {
    let width: Int
    let height: Int
    var pixels: [UInt32]

    init(width: Int, height: Int) {
        self.width = width
        self.height = height
        pixels = Array(repeating: 0, count: width * height)
    }

    mutating func set(_ x: Int, _ y: Int, _ rgb: UInt32, alpha: UInt32 = 255) {
        guard x >= 0, y >= 0, x < width, y < height else { return }
        if alpha >= 255 {
            pixels[y * width + x] = 0xFF00_0000 | rgb
        } else {
            let r = ((rgb >> 16) & 0xFF) * alpha / 255
            let g = ((rgb >> 8) & 0xFF) * alpha / 255
            let b = (rgb & 0xFF) * alpha / 255
            pixels[y * width + x] = (alpha << 24) | (r << 16) | (g << 8) | b
        }
    }

    func isFilled(_ x: Int, _ y: Int) -> Bool {
        guard x >= 0, y >= 0, x < width, y < height else { return false }
        return pixels[y * width + x] != 0
    }

    func texture() -> SKTexture {
        var data = pixels
        let image: CGImage? = data.withUnsafeMutableBytes { buffer in
            let context = CGContext(
                data: buffer.baseAddress, width: width, height: height,
                bitsPerComponent: 8, bytesPerRow: width * 4,
                space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)
            return context?.makeImage()
        }
        guard let cgImage = image else { return SKTexture() }
        let texture = SKTexture(cgImage: cgImage)
        texture.filteringMode = .nearest
        return texture
    }
}

enum Noise {
    private static let bayer: [Double] = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]

    static func hash(_ x: Int, _ y: Int, _ seed: Int) -> Double {
        var h = UInt64(truncatingIfNeeded: x &* 374_761_393 &+ y &* 668_265_263 &+ seed &* 1_442_695_041)
        h = (h ^ (h >> 13)) &* 1_274_126_177
        h ^= h >> 16
        return Double(h & 0xFFFF) / 65535
    }

    static func value(_ x: Double, _ y: Double, _ seed: Int) -> Double {
        let x0 = Int(floor(x)), y0 = Int(floor(y))
        let fx = x - floor(x), fy = y - floor(y)
        let sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy)
        let top = hash(x0, y0, seed) + (hash(x0 + 1, y0, seed) - hash(x0, y0, seed)) * sx
        let bottom = hash(x0, y0 + 1, seed) + (hash(x0 + 1, y0 + 1, seed) - hash(x0, y0 + 1, seed)) * sx
        return top + (bottom - top) * sy
    }

    /// Three octaves of value noise in the 0...1 range.
    static func fbm(_ x: Double, _ y: Double, _ seed: Int) -> Double {
        (value(x, y, seed) * 4 + value(x * 2, y * 2, seed + 7) * 2 + value(x * 4, y * 4, seed + 13)) / 7
    }

    /// Ordered dithering offset in -0.5...0.5, the classic 16-bit way to blend color bands.
    static func dither(_ x: Int, _ y: Int) -> Double {
        (bayer[(y & 3) * 4 + (x & 3)] + 0.5) / 16 - 0.5
    }

    static func band(_ value: Double, levels: Int, x: Int, y: Int, strength: Double = 0.6) -> Int {
        let level = Int(floor(value * Double(levels) + dither(x, y) * strength))
        return min(max(level, 0), levels - 1)
    }
}

enum ProceduralArt {
    static let leafTones: [[UInt32]] = [
        [0x0F3D2E, 0x1A5E3A, 0x2A8A47, 0x4DB05A, 0x8EDB6A],
        [0x123A35, 0x1D5C47, 0x2C8357, 0x4FA968, 0x9AD97C],
        [0x4A1F1A, 0x8A2F2A, 0xC2523A, 0xE88A4A, 0xF8C46A]
    ]

    static func tree(tones: [UInt32], seed: Int) -> SKTexture {
        var canvas = PixelCanvas(width: 28, height: 32)
        for y in 21..<31 {
            for x in 11..<17 {
                let color: UInt32 = x == 11 ? 0x2A160C : x == 16 ? 0x2A160C : x == 12 ? 0x8A5A36 : x >= 15 ? 0x3E2414 : 0x6B3E26
                canvas.set(x, y, color)
            }
        }
        for x in 9..<19 { canvas.set(x, 30, x == 9 || x == 18 ? 0x2A160C : 0x3E2414) }
        for x in 9..<19 { canvas.set(x, 31, 0x2A160C) }

        let blobs: [(Double, Double, Double)] = [(14, 11, 10.5), (7.5, 15, 6.5), (20.5, 15, 6.5), (14, 17, 7.5), (10, 7, 6), (18, 7, 6)]
        func inside(_ x: Int, _ y: Int) -> Bool {
            blobs.contains { hypot(Double(x) + 0.5 - $0.0, Double(y) + 0.5 - $0.1) <= $0.2 }
        }
        for y in 0..<26 {
            for x in 0..<28 where inside(x, y) {
                let isEdge = !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y - 1) || !inside(x, y + 1)
                if isEdge {
                    canvas.set(x, y, tones[0])
                    continue
                }
                let light = 1 - hypot(Double(x) - 9, Double(y) - 4) / 22
                let clump = Noise.value(Double(x) * 0.42, Double(y) * 0.42, seed)
                var shade = light * 0.75 + clump * 0.4 - 0.1
                if y > 18 { shade -= 0.15 }
                if !inside(x, y - 2) { shade += 0.15 }
                canvas.set(x, y, tones[Noise.band(shade, levels: 5, x: x, y: y, strength: 0.5)])
            }
        }
        return canvas.texture()
    }

    static func rock(seed: Int) -> SKTexture {
        let tones: [UInt32] = [0x22263A, 0x4A5272, 0x6E7A9A, 0x9AA8C4, 0xD0DAE8]
        var canvas = PixelCanvas(width: 18, height: 14)
        func inside(_ x: Int, _ y: Int) -> Bool {
            let px = Double(x) + 0.5, py = Double(y) + 0.5
            let body = pow((px - 9) / 8, 2) + pow((py - 8.5) / 5.2, 2) <= 1
            let bump = hypot(px - 7, py - 5.5) <= 4.2
            return body || bump
        }
        for y in 0..<14 {
            for x in 0..<18 where inside(x, y) {
                let isEdge = !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y - 1) || !inside(x, y + 1)
                if isEdge {
                    canvas.set(x, y, tones[0])
                    continue
                }
                let light = 1 - hypot(Double(x) - 5, Double(y) - 3) / 13
                let grain = Noise.value(Double(x) * 0.6, Double(y) * 0.6, seed)
                let shade = light * 0.85 + grain * 0.25 - 0.05
                canvas.set(x, y, tones[Noise.band(shade, levels: 5, x: x, y: y, strength: 0.4)])
                if y < 7 && Noise.value(Double(x) * 0.5, Double(y) * 0.5, seed + 3) > 0.62 {
                    canvas.set(x, y, y < 5 ? 0x4DB05A : 0x2E8A4A)
                }
            }
        }
        return canvas.texture()
    }

    static let groundShadow: SKTexture = {
        var canvas = PixelCanvas(width: 24, height: 8)
        for y in 0..<8 {
            for x in 0..<24 where pow((Double(x) + 0.5 - 12) / 12, 2) + pow((Double(y) + 0.5 - 4) / 4, 2) <= 1 {
                canvas.set(x, y, 0x0A2A1A, alpha: 90)
            }
        }
        return canvas.texture()
    }()

    /// Warm light from the top of the screen fading to nothing, for a sunny glow.
    static let sunlight: SKTexture = {
        var canvas = PixelCanvas(width: 4, height: 64)
        for y in 0..<64 {
            let alpha = UInt32(max(0, 60 - y * 2))
            for x in 0..<4 { canvas.set(x, y, 0xFFE8A0, alpha: alpha) }
        }
        let texture = canvas.texture()
        texture.filteringMode = .linear
        return texture
    }()
}
