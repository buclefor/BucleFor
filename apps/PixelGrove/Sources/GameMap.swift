import SpriteKit

enum Tile {
    case grass, path, water, tree, rock

    var isSolid: Bool { self == .water || self == .tree || self == .rock }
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

struct GameMap {
    static let tileSize = 16

    let width: Int
    let height: Int
    private(set) var tiles: [[Tile]]
    let spawnX: Int
    let spawnY: Int

    var pixelWidth: CGFloat { CGFloat(width * Self.tileSize) }
    var pixelHeight: CGFloat { CGFloat(height * Self.tileSize) }
    var spawnPoint: CGPoint { center(x: spawnX, y: spawnY) }

    init(width: Int, height: Int, seed: UInt64) {
        self.width = width
        self.height = height
        spawnX = width / 2 - 6
        spawnY = height / 2
        tiles = Array(repeating: Array(repeating: .grass, count: width), count: height)

        var rng = SeededGenerator(state: seed)
        for y in 0..<height {
            for x in 0..<width {
                let fx = Double(x), fy = Double(y)
                let isBorder = x < 2 || y < 2 || x >= width - 2 || y >= height - 2
                let nearSpawn = abs(x - spawnX) < 4 && abs(y - spawnY) < 4
                let forest = sin(fx * 0.31) + cos(fy * 0.27) + sin((fx + fy) * 0.17) * 0.8
                let lake = Self.ellipse(fx, fy, Double(width) * 0.72, Double(height) * 0.33, 7.5, 5.5)
                let pond = Self.ellipse(fx, fy, Double(width) * 0.22, Double(height) * 0.76, 3.5, 2.5)
                let wobble = Double.random(in: -0.15...0.15, using: &rng)
                let pathCenter = Double(height) / 2 + sin(fx * 0.25) * 3
                let roll = Double.random(in: 0..<1, using: &rng)

                if isBorder {
                    tiles[y][x] = .tree
                } else if lake + wobble < 1 || pond + wobble < 1 {
                    tiles[y][x] = .water
                } else if abs(fy - pathCenter) < 1.2 {
                    tiles[y][x] = .path
                } else if nearSpawn {
                    tiles[y][x] = .grass
                } else if forest > 1.7 || roll < 0.04 {
                    tiles[y][x] = .tree
                } else if roll < 0.055 {
                    tiles[y][x] = .rock
                }
            }
        }
    }

    private static func ellipse(_ x: Double, _ y: Double, _ cx: Double, _ cy: Double, _ rx: Double, _ ry: Double) -> Double {
        let dx = (x - cx) / rx, dy = (y - cy) / ry
        return dx * dx + dy * dy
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

    /// Checks a small box around a character's feet against solid tiles.
    func isBlocked(_ point: CGPoint, radius: CGFloat) -> Bool {
        for dx in [-radius, radius] {
            for dy in [0, radius] where tile(at: CGPoint(x: point.x + dx, y: point.y + dy)).isSolid {
                return true
            }
        }
        return false
    }

    /// Image row 0 is the top of the map, while tile row 0 is the bottom.
    private func imageOrigin(x: Int, y: Int) -> CGPoint {
        CGPoint(x: x * Self.tileSize, y: (height - 1 - y) * Self.tileSize)
    }

    func groundTexture() -> SKTexture {
        let size = Self.tileSize
        let image = PixelArt.render(width: width * size, height: height * size) { context in
            var rng = SeededGenerator(state: 99)
            for y in 0..<height {
                for x in 0..<width {
                    let origin = imageOrigin(x: x, y: y)
                    let tile = tiles[y][x]
                    let isPath = tile == .path
                    PixelArt.fill(context, isPath ? 0xC9A46A : 0x38B764, origin.x, origin.y, CGFloat(size), CGFloat(size))
                    for _ in 0..<12 {
                        let px = CGFloat(Int.random(in: 0..<size, using: &rng))
                        let py = CGFloat(Int.random(in: 0..<size, using: &rng))
                        PixelArt.fill(context, isPath ? 0xA8834F : 0x2E9A55, origin.x + px, origin.y + py)
                    }
                    if !isPath {
                        for _ in 0..<2 {
                            let px = CGFloat(Int.random(in: 1..<size - 1, using: &rng))
                            let py = CGFloat(Int.random(in: 1..<size - 2, using: &rng))
                            PixelArt.fill(context, 0x8EE07A, origin.x + px, origin.y + py, 1, 2)
                        }
                    }
                    if tile == .tree {
                        PixelArt.draw(Sprites.tree, in: context, at: origin)
                    } else if tile == .rock {
                        let top = origin.y + CGFloat(size - Sprites.rock.count)
                        PixelArt.draw(Sprites.rock, in: context, at: CGPoint(x: origin.x, y: top))
                    }
                }
            }
        }
        return PixelArt.pixelTexture(image)
    }

    /// One frame of the animated water layer: shimmering waves, foam edges and glints.
    func waterTexture(frame: Int) -> SKTexture {
        let size = Self.tileSize
        let last = CGFloat(size - 1)
        let image = PixelArt.render(width: width * size, height: height * size) { context in
            for y in 0..<height {
                for x in 0..<width where tiles[y][x] == .water {
                    let o = imageOrigin(x: x, y: y)
                    PixelArt.fill(context, 0x3B8FD9, o.x, o.y, CGFloat(size), CGFloat(size))
                    if tile(x: x, y: y + 1) != .water {
                        PixelArt.fill(context, 0xD8F6FF, o.x, o.y, CGFloat(size), 1)
                        PixelArt.fill(context, 0x73EFF7, o.x, o.y + 1, CGFloat(size), 1)
                    }
                    if tile(x: x, y: y - 1) != .water { PixelArt.fill(context, 0x73EFF7, o.x, o.y + last, CGFloat(size), 1) }
                    if tile(x: x - 1, y: y) != .water { PixelArt.fill(context, 0x73EFF7, o.x, o.y, 1, CGFloat(size)) }
                    if tile(x: x + 1, y: y) != .water { PixelArt.fill(context, 0x73EFF7, o.x + last, o.y, 1, CGFloat(size)) }

                    let seed = x * 7 + y * 13
                    for wave in 0..<2 {
                        let wx = CGFloat((seed * 3 + wave * 7 + frame * 2) % (size - 4) + 1)
                        let wy = CGFloat(4 + (seed + wave * 5) % (size - 6))
                        PixelArt.fill(context, 0x8FD3FF, o.x + wx, o.y + wy, 3, 1)
                    }
                    if (seed + frame) % 6 == 0 {
                        PixelArt.fill(context, 0xFFFFFF, o.x + CGFloat(seed % 12 + 2), o.y + CGFloat(seed % 9 + 3))
                    }
                }
            }
        }
        return PixelArt.pixelTexture(image)
    }
}
