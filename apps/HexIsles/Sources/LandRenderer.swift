import CoreGraphics
import UIKit

/// Builds the picture and the walkable shape of the land from whichever tiles are unlocked.
///
/// Every biome is painted over the whole map ahead of time (ground_0...2.png). Here each pixel
/// picks its biome from the unlocked tiles only, so a border between two biomes appears only once
/// both tiles are bought. The union of the unlocked tiles is then softened with a morphological
/// opening, which rounds every corner of the coast, and gets cliffs, an outline and foam.
/// The Python mirror of this code is coast_preview() in tools/build_art.py.
final class LandRenderer {
    static let width = 1120
    static let height = 1080
    static let cliffHeight = 14

    struct Result {
        let image: CGImage
        let land: [Bool]
        let biome: [UInt8]
    }

    private let grounds: [[UInt8]]
    private let blend: [UInt8]
    private let tileIndex: [Int8]
    private let roundness: [Int32]

    private static let outline: (UInt8, UInt8, UInt8) = (52, 30, 64)
    private static let cliffColors: [(CGFloat, CGFloat, CGFloat)] = [(196, 130, 86), (170, 112, 128), (222, 150, 90)]

    init() {
        let w = LandRenderer.width
        let h = LandRenderer.height
        grounds = (0..<3).map { LandRenderer.pixels(of: "ground_\($0)", width: w, height: h) }
        blend = LandRenderer.pixels(of: "blend", width: w, height: h)

        var tiles = [Int8](repeating: -1, count: w * h)
        var round = [Int32](repeating: 60, count: w * h)
        for y in 0..<h {
            for x in 0..<w {
                let point = LandRenderer.world(x: x, y: y)
                for tile in 0..<World.tileCount where World.isInside(point, tile: tile, inset: 0) {
                    tiles[y * w + x] = Int8(tile)
                    break
                }
                // How round the coast is here: 20-28 px, varying smoothly (in chamfer units of 1/3 px).
                let wave = sin(Double(x) * 0.031 + 1.3) * cos(Double(y) * 0.027) + sin(Double(x + y) * 0.013)
                round[y * w + x] = Int32((24 + wave * 2) * 3)
            }
        }
        tileIndex = tiles
        roundness = round
    }

    static func world(x: Int, y: Int) -> CGPoint {
        CGPoint(x: CGFloat(x) + 0.5 - CGFloat(width) / 2, y: CGFloat(height) / 2 - (CGFloat(y) + 0.5))
    }

    static func pixel(of point: CGPoint) -> (x: Int, y: Int) {
        (Int(floor(point.x + CGFloat(width) / 2)), Int(floor(CGFloat(height) / 2 - point.y)))
    }

    private static func pixels(of name: String, width: Int, height: Int) -> [UInt8] {
        var buffer = [UInt8](repeating: 0, count: width * height * 4)
        guard let image = UIImage(named: name)?.cgImage else { return buffer }
        buffer.withUnsafeMutableBytes { raw in
            guard let context = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                          bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
                                          bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return }
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        return buffer
    }

    /// Two-pass chamfer distance (3 straight, 4 diagonal) from every pixel to the nearest pixel where `isSource` is false.
    private static func distance(inside isSource: [Bool], width w: Int, height h: Int) -> [Int32] {
        let far: Int32 = 1 << 28
        var d = [Int32](repeating: 0, count: w * h)
        for i in 0..<(w * h) where isSource[i] { d[i] = far }
        for y in 0..<h {
            for x in 0..<w {
                let i = y * w + x
                guard d[i] > 0 else { continue }
                var best = d[i]
                if x > 0 { best = min(best, d[i - 1] + 3) }
                if y > 0 {
                    best = min(best, d[i - w] + 3)
                    if x > 0 { best = min(best, d[i - w - 1] + 4) }
                    if x < w - 1 { best = min(best, d[i - w + 1] + 4) }
                }
                d[i] = best
            }
        }
        for y in stride(from: h - 1, through: 0, by: -1) {
            for x in stride(from: w - 1, through: 0, by: -1) {
                let i = y * w + x
                guard d[i] > 0 else { continue }
                var best = d[i]
                if x < w - 1 { best = min(best, d[i + 1] + 3) }
                if y < h - 1 {
                    best = min(best, d[i + w] + 3)
                    if x < w - 1 { best = min(best, d[i + w + 1] + 4) }
                    if x > 0 { best = min(best, d[i + w - 1] + 4) }
                }
                d[i] = best
            }
        }
        return d
    }

    func render(unlocked: Set<Int>) -> Result? {
        let w = LandRenderer.width
        let h = LandRenderer.height
        let n = w * h

        // 1. Ground that may rise: inside an unlocked tile and not a lake or bay.
        var area = [Bool](repeating: false, count: n)
        for i in 0..<n where blend[i * 4 + 3] > 0 {
            let tile = Int(tileIndex[i])
            if tile >= 0, unlocked.contains(tile) { area[i] = true }
        }

        // 2. Round the coast: keep what lies within `roundness` of the deep interior.
        let inner = LandRenderer.distance(inside: area, width: w, height: h)
        var core = [Bool](repeating: false, count: n)
        for i in 0..<n { core[i] = inner[i] > roundness[i] }
        let notCore = core.map { !$0 }
        let outer = LandRenderer.distance(inside: notCore, width: w, height: h)
        var land = [Bool](repeating: false, count: n)
        for i in 0..<n { land[i] = area[i] && outer[i] <= roundness[i] }

        // 3. Biome of every land pixel, chosen among the unlocked tiles only.
        let centers = unlocked.map { (point: World.center(of: $0), biome: World.tiles[$0].biome.rawValue) }
        var biome = [UInt8](repeating: 0, count: n)
        for y in 0..<h {
            for x in 0..<w {
                let i = y * w + x
                guard land[i] else { continue }
                let p = LandRenderer.world(x: x, y: y)
                let px = p.x + CGFloat(Int(blend[i * 4]) - 128)
                let py = p.y + CGFloat(Int(blend[i * 4 + 1]) - 128)
                var nearest = (CGFloat.greatestFiniteMagnitude, CGFloat.greatestFiniteMagnitude, CGFloat.greatestFiniteMagnitude)
                for center in centers {
                    let d = hypot(px - center.point.x, py - center.point.y)
                    switch center.biome {
                    case 0: nearest.0 = min(nearest.0, d)
                    case 1: nearest.1 = min(nearest.1, d)
                    default: nearest.2 = min(nearest.2, d)
                    }
                }
                let distances = [nearest.0, nearest.1, nearest.2]
                var first = 0
                for b in 1..<3 where distances[b] < distances[first] { first = b }
                var second = first == 0 ? 1 : 0
                for b in 0..<3 where b != first && distances[b] < distances[second] { second = b }
                var chosen = first
                if distances[second] < .greatestFiniteMagnitude {
                    let t = min(1, max(0, (distances[second] - distances[first]) / 80))
                    let threshold = 0.5 * pow(1 - t, 1.3)
                    if CGFloat(blend[i * 4 + 2]) / 255 < threshold { chosen = second }
                }
                biome[i] = UInt8(chosen)
            }
        }

        // 4. Cliffs hang below every coast; remember the biome of the land above for their colour.
        var cliffDepth = [Int](repeating: 0, count: n)
        for x in 0..<w {
            var run = LandRenderer.cliffHeight + 1
            var above: UInt8 = 0
            for y in 0..<h {
                let i = y * w + x
                if land[i] {
                    run = 0
                    above = biome[i]
                } else {
                    run += 1
                    if run <= LandRenderer.cliffHeight {
                        cliffDepth[i] = run
                        biome[i] = above
                    }
                }
            }
        }
        var solid = [Bool](repeating: false, count: n)
        for i in 0..<n { solid[i] = land[i] || cliffDepth[i] > 0 }
        let sea = LandRenderer.distance(inside: solid.map { !$0 }, width: w, height: h)

        // 5. Paint.
        var out = [UInt8](repeating: 0, count: n * 4)
        for y in 0..<h {
            for x in 0..<w {
                let i = y * w + x
                let o = i * 4
                if land[i] {
                    let layer = grounds[Int(biome[i])]
                    var r = CGFloat(layer[o]), g = CGFloat(layer[o + 1]), b = CGFloat(layer[o + 2])
                    if y + 1 < h, land[i + w], biome[i + w] != biome[i] {
                        r *= 0.88; g *= 0.88; b *= 0.88
                    }
                    if y >= 2, !land[i - 2 * w] {
                        r = min(255, r * 1.12 + 10); g = min(255, g * 1.12 + 10); b = min(255, b * 1.12 + 10)
                    }
                    out[o] = UInt8(r); out[o + 1] = UInt8(g); out[o + 2] = UInt8(b); out[o + 3] = 255
                } else if cliffDepth[i] > 0 {
                    let base = LandRenderer.cliffColors[Int(biome[i])]
                    let depth = cliffDepth[i]
                    var factor: CGFloat = depth <= 2 ? 1.18 : (CGFloat(depth) > CGFloat(LandRenderer.cliffHeight) * 0.55 ? 0.82 : 1)
                    if depth > 4, depth < LandRenderer.cliffHeight - 2, (x * 7 + y * 13) % 41 == 0 { factor = 0.7 }
                    func tone(_ c: CGFloat) -> UInt8 { factor >= 1 ? UInt8(min(255, c + (255 - c) * (factor - 1))) : UInt8(c * factor) }
                    out[o] = tone(base.0); out[o + 1] = tone(base.1); out[o + 2] = tone(base.2); out[o + 3] = 255
                } else if sea[i] <= 3 {
                    out[o] = LandRenderer.outline.0; out[o + 1] = LandRenderer.outline.1; out[o + 2] = LandRenderer.outline.2; out[o + 3] = 255
                } else if sea[i] <= 18 {
                    // Foam, premultiplied white.
                    out[o] = 110; out[o + 1] = 110; out[o + 2] = 110; out[o + 3] = 110
                }
            }
        }

        let data = Data(out) as CFData
        guard let provider = CGDataProvider(data: data),
              let image = CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4,
                                  space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                                  provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
        else { return nil }
        return Result(image: image, land: land, biome: biome)
    }
}
