import SpriteKit

enum Tile {
    case grass, path, water, tree, rock

    var isSolid: Bool { self == .tree || self == .rock }
}

/// Small deterministic random generator, so the same world is built every launch.
struct SeededGenerator: RandomNumberGenerator {
    var state: UInt64

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var value = state
        value = (value ^ (value >> 30)) &* 0xBF58_476D_1CE4_E5B9
        value = (value ^ (value >> 27)) &* 0x94D0_49BB_1331_11EB
        return value ^ (value >> 31)
    }
}

/// The world: a tile grid for gameplay plus per-pixel fields so shores and paths look organic.
struct GameMap {
    static let tileSize = 16

    let width: Int
    let height: Int
    private(set) var tiles: [[Tile]]
    let spawnX: Int
    let spawnY: Int
    private let pixelColumns: Int
    private let pixelRows: Int
    /// Below 1 is water; the value grows smoothly away from each lake's center.
    private var waterField: [Float]

    var pixelWidth: CGFloat { CGFloat(pixelColumns) }
    var pixelHeight: CGFloat { CGFloat(pixelRows) }
    var spawnPoint: CGPoint { center(x: spawnX, y: spawnY) }

    init(width: Int, height: Int, seed: UInt64) {
        self.width = width
        self.height = height
        spawnX = width / 2 - 6
        spawnY = height / 2 + 3
        pixelColumns = width * Self.tileSize
        pixelRows = height * Self.tileSize
        tiles = Array(repeating: Array(repeating: .grass, count: width), count: height)
        waterField = Array(repeating: 9, count: pixelColumns * pixelRows)

        let size = Double(Self.tileSize)
        let lakes: [(Double, Double, Double, Double)] = [
            (Double(width) * 0.72 * size, Double(height) * 0.33 * size, 7.5 * size, 5.5 * size),
            (Double(width) * 0.22 * size, Double(height) * 0.76 * size, 3.8 * size, 2.8 * size)
        ]
        for wy in 0..<pixelRows {
            for wx in 0..<pixelColumns {
                let px = Double(wx), py = Double(wy)
                var field = 9.0
                for (cx, cy, rx, ry) in lakes {
                    let dx = (px - cx) / rx, dy = (py - cy) / ry
                    let raw = dx * dx + dy * dy
                    if raw < 2.5 { field = min(field, raw + (Noise.fbm(px * 0.022, py * 0.022, 1) - 0.5) * 0.7) }
                }
                waterField[wy * pixelColumns + wx] = Float(field)
            }
        }

        var rng = SeededGenerator(state: seed)
        for y in 0..<height {
            for x in 0..<width {
                let fx = Double(x), fy = Double(y)
                let isBorder = x < 2 || y < 2 || x >= width - 2 || y >= height - 2
                let nearSpawn = abs(x - spawnX) < 4 && abs(y - spawnY) < 4
                let forest = sin(fx * 0.31) + cos(fy * 0.27) + sin((fx + fy) * 0.17) * 0.8
                let middle = center(x: x, y: y)
                let water = field(at: middle)
                let roll = Double.random(in: 0..<1, using: &rng)

                if isBorder {
                    tiles[y][x] = .tree
                } else if water < 1 {
                    tiles[y][x] = .water
                } else if pathDistance(middle) < 14 {
                    tiles[y][x] = .path
                } else if nearSpawn || water < 1.45 {
                    tiles[y][x] = .grass
                } else if forest > 1.7 || roll < 0.04 {
                    tiles[y][x] = .tree
                } else if roll < 0.065 {
                    tiles[y][x] = .rock
                }
            }
        }
    }

    // MARK: - Queries

    func isBorder(x: Int, y: Int) -> Bool {
        x < 2 || y < 2 || x >= width - 2 || y >= height - 2
    }

    mutating func setTile(_ tile: Tile, x: Int, y: Int) {
        tiles[y][x] = tile
    }

    func tile(x: Int, y: Int) -> Tile {
        guard x >= 0, y >= 0, x < width, y < height else { return .tree }
        return tiles[y][x]
    }

    func tile(at point: CGPoint) -> Tile {
        let size = CGFloat(Self.tileSize)
        return tile(x: Int(floor(point.x / size)), y: Int(floor(point.y / size)))
    }

    func center(x: Int, y: Int) -> CGPoint {
        let size = CGFloat(Self.tileSize)
        return CGPoint(x: (CGFloat(x) + 0.5) * size, y: (CGFloat(y) + 0.5) * size)
    }

    private func field(px: Int, py: Int) -> Double {
        guard px >= 0, py >= 0, px < pixelColumns, py < pixelRows else { return 9 }
        return Double(waterField[py * pixelColumns + px])
    }

    func field(at point: CGPoint) -> Double { field(px: Int(point.x), py: Int(point.y)) }

    /// Vertical distance from the winding dirt road that crosses the map.
    func pathDistance(_ point: CGPoint) -> Double {
        let x = Double(point.x)
        let center = Double(pixelRows) / 2 + sin(x / 16 * 0.25) * 48 + (Noise.value(x * 0.03, 0.5, 2) - 0.5) * 14
        return abs(Double(point.y) - center)
    }

    /// Checks a small box around a character's feet against solid tiles and water.
    func isBlocked(_ point: CGPoint, radius: CGFloat) -> Bool {
        for dx in [-radius, radius] {
            for dy in [0, radius] {
                let corner = CGPoint(x: point.x + dx, y: point.y + dy)
                if tile(at: corner).isSolid || field(at: corner) < 1 { return true }
            }
        }
        return false
    }

    // MARK: - Rendering

    func groundTexture() -> SKTexture {
        let grass: [UInt32] = [0x1F6B3E, 0x2E8A4A, 0x3FA656, 0x5CC060]
        let dirt: [UInt32] = [0x8A6A44, 0xA8834F, 0xC9A46A]
        let sand: [UInt32] = [0xB89A62, 0xD4B87A, 0xE8D49A]
        var canvas = PixelCanvas(width: pixelColumns, height: pixelRows)
        for py in 0..<pixelRows {
            let wy = pixelRows - 1 - py
            for wx in 0..<pixelColumns {
                let px = Double(wx), pyWorld = Double(wy)
                let water = field(px: wx, py: wy)
                let detail = Noise.hash(wx, wy, 5)
                let color: UInt32
                if water < 1.04 {
                    color = 0x9C7E50
                } else if water < 1.16 {
                    let tone = Noise.fbm(px * 0.12, pyWorld * 0.12, 8)
                    color = detail < 0.04 ? 0xF4E6B8 : sand[Noise.band(tone, levels: 3, x: wx, y: wy)]
                } else if water < 1.19 {
                    color = 0x2A7A45
                } else {
                    let road = pathDistance(CGPoint(x: wx, y: wy))
                    let edge = 12 + (Noise.value(px * 0.1, pyWorld * 0.1, 4) - 0.5) * 6
                    if road < edge - 1.5 {
                        let tone = Noise.fbm(px * 0.15, pyWorld * 0.15, 6)
                        color = detail < 0.012 ? 0xE6D29E : dirt[Noise.band(tone, levels: 3, x: wx, y: wy)]
                    } else if road < edge {
                        color = 0x6E5236
                    } else if road < edge + 1.5 {
                        color = 0x23683B
                    } else {
                        let tone = Noise.fbm(px * 0.035, pyWorld * 0.035, 3) * 0.8 + Noise.value(px * 0.2, pyWorld * 0.2, 9) * 0.25
                        if detail < 0.02 {
                            color = 0x9BE57E
                        } else if detail > 0.975 {
                            color = 0x175234
                        } else {
                            color = grass[Noise.band(tone, levels: 4, x: wx, y: wy)]
                        }
                    }
                }
                canvas.set(wx, py, color)
            }
        }
        // Grass blades: a light tip above a mid-tone stem.
        var rng = SeededGenerator(state: 21)
        for _ in 0..<(width * height * 3) {
            let wx = Int.random(in: 0..<pixelColumns, using: &rng), wy = Int.random(in: 2..<pixelRows, using: &rng)
            guard field(px: wx, py: wy) > 1.25, pathDistance(CGPoint(x: wx, y: wy)) > 16 else { continue }
            let py = pixelRows - 1 - wy
            canvas.set(wx, py, 0x8EDB6A)
            canvas.set(wx, py + 1, 0x4DB05A)
            canvas.set(wx + 1, py + 1, 0x2E8A4A)
        }
        return canvas.texture()
    }

    /// One frame of the animated water: depth bands, rolling foam on the shore and glints.
    func waterTexture(frame: Int, frameCount: Int) -> SKTexture {
        let water: [UInt32] = [0x1B3F8A, 0x2459B0, 0x2D73C9, 0x3B8FD9, 0x5FB4EA]
        let phase = Double(frame) / Double(frameCount) * .pi * 2
        var canvas = PixelCanvas(width: pixelColumns, height: pixelRows)
        for wy in 0..<pixelRows {
            let py = pixelRows - 1 - wy
            for wx in 0..<pixelColumns {
                let depth = field(px: wx, py: wy)
                guard depth < 1 else { continue }
                let x = Double(wx), y = Double(wy)
                let foamLine = 0.93 + 0.03 * sin(phase + x * 0.09 + y * 0.07)
                var color = water[Noise.band(depth * 1.05, levels: 5, x: wx, y: wy, strength: 0.7)]
                if depth > foamLine + 0.035 {
                    color = 0xE8FBFF
                } else if depth > foamLine {
                    color = 0xA8E4FA
                } else {
                    let wave = sin(x * 0.21 + y * 0.08 + phase) + sin(x * 0.05 - y * 0.23 - phase)
                    if wave > 1.65 { color = 0x8CCDF4 }
                    if Noise.hash(wx / 2, wy / 2, frame) > 0.9992 { color = 0xFFFFFF }
                }
                canvas.set(wx, py, color)
            }
        }
        return canvas.texture()
    }
}
