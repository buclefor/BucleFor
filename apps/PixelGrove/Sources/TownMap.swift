import SpriteKit
import UIKit

private struct TownInfo: Decodable {
    struct Street: Decodable {
        let name: String
        let points: [[Double]]
    }

    let width: Int
    let height: Int
    let chunk: Int
    let cell: Int
    let spawn: [Double]
    let streets: [Street]
}

/// The real street plan of Fuentes de Andalucía, pre-rendered as pixel art by tools/build_town.py.
final class TownMap {
    let width: CGFloat
    let height: CGFloat
    let spawnPoint: CGPoint
    let cellSize: CGFloat
    let columns: Int
    let rows: Int
    private let cells: [UInt8]
    private let chunkSize: Int
    private let streets: [(name: String, points: [CGPoint])]

    init() {
        let info = TownMap.loadInfo()
        width = CGFloat(info.width)
        height = CGFloat(info.height)
        chunkSize = info.chunk
        cellSize = CGFloat(info.cell)
        spawnPoint = CGPoint(x: info.spawn[0], y: info.spawn[1])
        streets = info.streets.map { street in
            (street.name, street.points.map { CGPoint(x: $0[0], y: $0[1]) })
        }

        let data = TownMap.resource("town_collision", "bin").flatMap { try? Data(contentsOf: $0) } ?? Data()
        let bytes = [UInt8](data)
        if bytes.count > 4 {
            columns = Int(bytes[0]) | Int(bytes[1]) << 8
            rows = Int(bytes[2]) | Int(bytes[3]) << 8
            cells = Array(bytes[4...])
        } else {
            columns = 1
            rows = 1
            cells = [0]
        }
    }

    private static func resource(_ name: String, _ type: String) -> URL? {
        Bundle.main.url(forResource: name, withExtension: type)
    }

    private static func loadInfo() -> TownInfo {
        guard let url = resource("town_info", "json"), let data = try? Data(contentsOf: url),
              let info = try? JSONDecoder().decode(TownInfo.self, from: data) else {
            return TownInfo(width: 512, height: 512, chunk: 512, cell: 4, spawn: [256, 256], streets: [])
        }
        return info
    }

    static func texture(_ name: String) -> SKTexture? {
        guard let url = resource(name, "png"), let image = UIImage(contentsOfFile: url.path) else { return nil }
        let texture = SKTexture(image: image)
        texture.filteringMode = .nearest
        return texture
    }

    /// Adds the ground layer and the roof layer (drawn over characters) as grids of chunks.
    func addLayers(to world: SKNode, groundZ: CGFloat, roofZ: CGFloat) -> [SKSpriteNode] {
        var roofs: [SKSpriteNode] = []
        let chunk = CGFloat(chunkSize)
        let chunkRows = Int(ceil(height / chunk)), chunkColumns = Int(ceil(width / chunk))
        for row in 0..<chunkRows {
            for column in 0..<chunkColumns {
                for (layer, z) in [("base", groundZ), ("top", roofZ)] {
                    guard let texture = TownMap.texture("town_\(layer)_\(row)_\(column)") else { continue }
                    let sprite = SKSpriteNode(texture: texture)
                    sprite.anchorPoint = CGPoint(x: 0, y: 1)
                    sprite.position = CGPoint(x: CGFloat(column) * chunk, y: height - CGFloat(row) * chunk)
                    sprite.zPosition = z
                    world.addChild(sprite)
                    if layer == "top" { roofs.append(sprite) }
                }
            }
        }
        return roofs
    }

    // MARK: - Grid queries

    func cell(at point: CGPoint) -> (column: Int, row: Int) {
        (Int(floor(point.x / cellSize)), Int(floor((height - point.y) / cellSize)))
    }

    func center(column: Int, row: Int) -> CGPoint {
        CGPoint(x: (CGFloat(column) + 0.5) * cellSize, y: height - (CGFloat(row) + 0.5) * cellSize)
    }

    func flags(column: Int, row: Int) -> UInt8 {
        guard column >= 0, row >= 0, column < columns, row < rows else { return 1 }
        return cells[row * columns + column]
    }

    func isBlocked(column: Int, row: Int) -> Bool { flags(column: column, row: row) & 1 != 0 }

    func isBlocked(_ point: CGPoint) -> Bool {
        let c = cell(at: point)
        return isBlocked(column: c.column, row: c.row)
    }

    func isUnderRoof(_ point: CGPoint) -> Bool {
        let c = cell(at: point)
        return flags(column: c.column, row: c.row) & 4 != 0
    }

    func isOpenStreet(column: Int, row: Int) -> Bool { flags(column: column, row: row) & 2 != 0 }

    /// Checks the small box around a character's feet.
    func isBlocked(_ point: CGPoint, radius: CGFloat) -> Bool {
        for dx in [-radius, radius] {
            for dy in [-radius * 0.5, radius * 0.5] where isBlocked(CGPoint(x: point.x + dx, y: point.y + dy)) {
                return true
            }
        }
        return false
    }

    func hasLineOfSight(from a: CGPoint, to b: CGPoint) -> Bool {
        let distance = hypot(b.x - a.x, b.y - a.y)
        let steps = Int(distance / 4)
        guard steps > 1 else { return true }
        for step in 1..<steps {
            let t = CGFloat(step) / CGFloat(steps)
            if isBlocked(CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)) { return false }
        }
        return true
    }

    func streetName(near point: CGPoint) -> String {
        var best = ""
        var bestDistance = CGFloat.greatestFiniteMagnitude
        for street in streets {
            for index in 1..<max(street.points.count, 1) {
                let d = TownMap.distance(point, segment: street.points[index - 1], street.points[index])
                if d < bestDistance {
                    bestDistance = d
                    best = street.name
                }
            }
        }
        return bestDistance < 60 ? best : ""
    }

    private static func distance(_ p: CGPoint, segment a: CGPoint, _ b: CGPoint) -> CGFloat {
        let dx = b.x - a.x, dy = b.y - a.y
        let lengthSquared = dx * dx + dy * dy
        guard lengthSquared > 0 else { return hypot(p.x - a.x, p.y - a.y) }
        let t = max(0, min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / lengthSquared))
        return hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
    }

    // MARK: - Path finding

    /// Breadth-first distances (in cells) from the target to every reachable cell, for zombie navigation.
    func flowField(toward target: CGPoint) -> [Int32] {
        var distances = [Int32](repeating: -1, count: columns * rows)
        let start = cell(at: target)
        guard !isBlocked(column: start.column, row: start.row) else { return distances }
        var queue = [Int]()
        queue.reserveCapacity(columns * rows / 2)
        let startIndex = start.row * columns + start.column
        distances[startIndex] = 0
        queue.append(startIndex)
        var head = 0
        while head < queue.count {
            let index = queue[head]
            head += 1
            let column = index % columns, row = index / columns
            let next = distances[index] + 1
            if next > 220 { continue }
            for (dc, dr) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                let c = column + dc, r = row + dr
                guard c >= 0, r >= 0, c < columns, r < rows else { continue }
                let neighbor = r * columns + c
                if distances[neighbor] == -1 && cells[neighbor] & 1 == 0 {
                    distances[neighbor] = next
                    queue.append(neighbor)
                }
            }
        }
        return distances
    }

    func randomStreetPoint(awayFrom point: CGPoint, minimum: CGFloat, maximum: CGFloat) -> CGPoint? {
        for _ in 0..<200 {
            let angle = CGFloat.random(in: 0...(2 * .pi))
            let radius = CGFloat.random(in: minimum...maximum)
            let candidate = CGPoint(x: point.x + cos(angle) * radius, y: point.y + sin(angle) * radius)
            let c = cell(at: candidate)
            if isOpenStreet(column: c.column, row: c.row) && !isBlocked(candidate, radius: 5) { return candidate }
        }
        return nil
    }
}
