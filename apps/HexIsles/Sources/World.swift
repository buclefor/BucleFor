import SpriteKit
import UIKit

enum ItemKind: String, CaseIterable, Identifiable {
    case coin, wood, stone, berry, flower, gold, goo, fruit, mushroom

    var id: String { rawValue }
    var textureName: String { "item_" + rawValue }

    var title: String {
        switch self {
        case .coin: return "Coins"
        case .wood: return "Wood"
        case .stone: return "Stone"
        case .berry: return "Berries"
        case .flower: return "Flowers"
        case .gold: return "Gold"
        case .goo: return "Slime goo"
        case .fruit: return "Cactus fruit"
        case .mushroom: return "Mushrooms"
        }
    }
}

struct Drop {
    let item: ItemKind
    let amount: ClosedRange<Int>
    let chance: CGFloat
}

enum ResourceKind {
    case tree, pinkTree, cactus, rock, sandRock, goldOre, bush, flowers, mushrooms

    var textureName: String {
        switch self {
        case .tree: return "res_tree"
        case .pinkTree: return "res_tree_pink"
        case .cactus: return "res_cactus"
        case .rock: return "res_rock"
        case .sandRock: return "res_rock_sand"
        case .goldOre: return "res_gold_ore"
        case .bush: return "res_bush"
        case .flowers: return "res_flowers"
        case .mushrooms: return "res_mushrooms"
        }
    }

    var health: Int {
        switch self {
        case .flowers: return 1
        case .bush, .mushrooms: return 2
        case .tree, .pinkTree, .cactus: return 3
        case .rock, .sandRock: return 4
        case .goldOre: return 6
        }
    }

    var isMineral: Bool {
        switch self {
        case .rock, .sandRock, .goldOre: return true
        default: return false
        }
    }

    /// Collision radius around the base of the resource.
    var radius: CGFloat {
        switch self {
        case .flowers: return 0
        case .bush, .mushrooms: return 5
        default: return 6
        }
    }

    var particleColor: UIColor {
        switch self {
        case .tree, .bush, .cactus: return UIColor(red: 0.45, green: 0.82, blue: 0.4, alpha: 1)
        case .pinkTree, .flowers: return UIColor(red: 1, green: 0.65, blue: 0.8, alpha: 1)
        case .rock: return UIColor(red: 0.72, green: 0.72, blue: 0.8, alpha: 1)
        case .sandRock: return UIColor(red: 0.9, green: 0.7, blue: 0.48, alpha: 1)
        case .goldOre: return UIColor(red: 1, green: 0.82, blue: 0.25, alpha: 1)
        case .mushrooms: return UIColor(red: 0.95, green: 0.35, blue: 0.38, alpha: 1)
        }
    }

    var drops: [Drop] {
        switch self {
        case .tree, .pinkTree: return [Drop(item: .wood, amount: 2...3, chance: 1)]
        case .cactus: return [Drop(item: .fruit, amount: 1...2, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.25)]
        case .rock, .sandRock: return [Drop(item: .stone, amount: 2...3, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.4)]
        case .goldOre: return [Drop(item: .gold, amount: 1...2, chance: 1), Drop(item: .coin, amount: 2...3, chance: 1)]
        case .bush: return [Drop(item: .berry, amount: 1...2, chance: 1)]
        case .flowers: return [Drop(item: .flower, amount: 1...2, chance: 1)]
        case .mushrooms: return [Drop(item: .mushroom, amount: 1...2, chance: 1), Drop(item: .coin, amount: 1...1, chance: 0.3)]
        }
    }
}

enum Biome: Int {
    case meadow = 0, blossom, desert

    var resources: [(kind: ResourceKind, weight: Int)] {
        switch self {
        case .meadow: return [(.tree, 4), (.rock, 3), (.bush, 2), (.flowers, 2), (.goldOre, 1)]
        case .blossom: return [(.pinkTree, 4), (.flowers, 3), (.mushrooms, 2), (.rock, 2), (.bush, 1)]
        case .desert: return [(.cactus, 3), (.sandRock, 3), (.goldOre, 2)]
        }
    }

    /// Row of the slime sheet with this biome's colour.
    var slimeRow: Int { rawValue }
}

struct LandTile {
    let name: String
    let tier: Int
    let price: Int
    let slimeCount: Int
    /// Top-left corner of the tile images in world coordinates (printed by tools/build_art.py).
    let imageCorner: CGPoint
}

/// Seven big pointy-top hexagonal tiles of land that join edge to edge into one island:
/// the home tile in the middle and six around it, counter-clockwise from the east.
enum World {
    static let radius: CGFloat = 280
    static let spacing: CGFloat = sqrt(3) * radius
    static let apothem: CGFloat = radius * sqrt(3) / 2
    static let resourceCap = 36

    static let tiles: [LandTile] = [
        LandTile(name: "Home Meadow", tier: 0, price: 0, slimeCount: 3, imageCorner: CGPoint(x: -253, y: 290)),
        LandTile(name: "Sunny Meadow", tier: 1, price: 10, slimeCount: 4, imageCorner: CGPoint(x: 231, y: 290)),
        LandTile(name: "Blossom Grove", tier: 2, price: 25, slimeCount: 5, imageCorner: CGPoint(x: -11, y: 710)),
        LandTile(name: "Petal Hills", tier: 3, price: 40, slimeCount: 5, imageCorner: CGPoint(x: -496, y: 710)),
        LandTile(name: "Golden Dunes", tier: 3, price: 30, slimeCount: 5, imageCorner: CGPoint(x: -738, y: 291)),
        LandTile(name: "Cactus Flats", tier: 4, price: 50, slimeCount: 6, imageCorner: CGPoint(x: -496, y: -129)),
        LandTile(name: "Breezy Meadow", tier: 1, price: 15, slimeCount: 4, imageCorner: CGPoint(x: -11, y: -130)),
    ]

    static var tileCount: Int { tiles.count }

    static func center(of tile: Int) -> CGPoint {
        guard tile > 0 else { return .zero }
        let angle = CGFloat(tile - 1) * .pi / 3
        return CGPoint(x: cos(angle) * spacing, y: sin(angle) * spacing)
    }

    /// True when the point lies on the tile, at least `inset` away from its edge.
    static func isInside(_ point: CGPoint, tile: Int, inset: CGFloat) -> Bool {
        let c = center(of: tile)
        let x = abs(point.x - c.x)
        let y = abs(point.y - c.y)
        let r = radius - inset * 2 / sqrt(3)
        return x <= apothem - inset && y + x / sqrt(3) <= r
    }

    static func neighbors(of tile: Int) -> [Int] {
        let p = center(of: tile)
        return (0..<tileCount).filter { other in
            guard other != tile else { return false }
            let q = center(of: other)
            return abs(hypot(p.x - q.x, p.y - q.y) - spacing) < 1
        }
    }

    /// Distance from a point to the edge shared by two neighbouring tiles.
    static func distance(from point: CGPoint, toEdgeBetween a: Int, and b: Int) -> CGFloat {
        let p = center(of: a)
        let q = center(of: b)
        let mid = CGPoint(x: (p.x + q.x) / 2, y: (p.y + q.y) / 2)
        let length = hypot(q.x - p.x, q.y - p.y)
        let along = CGVector(dx: -(q.y - p.y) / length, dy: (q.x - p.x) / length)
        let rx = point.x - mid.x
        let ry = point.y - mid.y
        let t = max(-radius / 2, min(radius / 2, rx * along.dx + ry * along.dy))
        return hypot(rx - along.dx * t, ry - along.dy * t)
    }

    // MARK: Biome map

    private static let mapWidth: CGFloat = 1560
    private static let mapHeight: CGFloat = 1500
    private static let cell: CGFloat = 4

    private static let biomeMap: (columns: Int, rows: Int, cells: [UInt8]) = {
        guard let url = Bundle.main.url(forResource: "biome_map", withExtension: "bin"),
              let data = try? Data(contentsOf: url), data.count > 4 else { return (0, 0, []) }
        let bytes = [UInt8](data)
        let columns = Int(bytes[0]) | Int(bytes[1]) << 8
        let rows = Int(bytes[2]) | Int(bytes[3]) << 8
        return (columns, rows, Array(bytes[4...]))
    }()

    /// The ground type at a point; borders between biomes are patchy, as painted.
    static func biome(at point: CGPoint) -> Biome {
        let map = biomeMap
        let column = Int((point.x + mapWidth / 2) / cell)
        let row = Int((mapHeight / 2 - point.y) / cell)
        guard column >= 0, row >= 0, column < map.columns, row < map.rows,
              row * map.columns + column < map.cells.count else { return .meadow }
        return Biome(rawValue: Int(map.cells[row * map.columns + column])) ?? .meadow
    }
}

enum Art {
    private static var cache: [String: SKTexture] = [:]

    static func texture(_ name: String) -> SKTexture {
        if let texture = cache[name] { return texture }
        let texture = SKTexture(imageNamed: name)
        texture.filteringMode = .nearest
        cache[name] = texture
        return texture
    }

    /// Frames of a sprite sheet, read left to right on one row (row 0 is the top of the image).
    static func frames(_ name: String, frameWidth: CGFloat, frameHeight: CGFloat, row: Int = 0) -> [SKTexture] {
        let sheet = texture(name)
        let size = sheet.size()
        let columns = Int(size.width / frameWidth)
        let w = frameWidth / size.width
        let h = frameHeight / size.height
        let y = 1 - CGFloat(row + 1) * h
        return (0..<columns).map { column -> SKTexture in
            let frame = SKTexture(rect: CGRect(x: CGFloat(column) * w, y: y, width: w, height: h), in: sheet)
            frame.filteringMode = .nearest
            return frame
        }
    }
}
