import SpriteKit
import UIKit

private struct CityInfo: Decodable {
    let width: Int
    let height: Int
    let chunk: Int
    let cell: Int
    let spawn: [Double]
}

/// The city district, pre-rendered as pixel art by tools/build_city.py.
final class CityMap {
    let width: CGFloat
    let height: CGFloat
    let spawnPoint: CGPoint
    let cellSize: CGFloat
    let columns: Int
    let rows: Int
    private let cells: [UInt8]
    private let chunkSize: Int

    init() {
        let info: CityInfo
        if let url = Bundle.main.url(forResource: "city_info", withExtension: "json"),
           let data = try? Data(contentsOf: url), let decoded = try? JSONDecoder().decode(CityInfo.self, from: data) {
            info = decoded
        } else {
            info = CityInfo(width: 1024, height: 1024, chunk: 1024, cell: 8, spawn: [512, 512])
        }
        width = CGFloat(info.width)
        height = CGFloat(info.height)
        chunkSize = info.chunk
        cellSize = CGFloat(info.cell)
        spawnPoint = CGPoint(x: info.spawn[0], y: info.spawn[1])

        let bytes = Bundle.main.url(forResource: "city_collision", withExtension: "bin")
            .flatMap { try? Data(contentsOf: $0) }.map { [UInt8]($0) } ?? []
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

    static func texture(_ name: String) -> SKTexture? {
        guard let url = Bundle.main.url(forResource: name, withExtension: "png"),
              let image = UIImage(contentsOfFile: url.path) else { return nil }
        let texture = SKTexture(image: image)
        texture.filteringMode = .nearest
        return texture
    }

    /// Adds the ground layer and the canopy layer (drawn over characters); returns the canopy sprites.
    func addLayers(to world: SKNode, groundZ: CGFloat, canopyZ: CGFloat) -> [SKSpriteNode] {
        var canopies: [SKSpriteNode] = []
        let chunk = CGFloat(chunkSize)
        for row in 0..<Int(ceil(height / chunk)) {
            for column in 0..<Int(ceil(width / chunk)) {
                for (layer, z) in [("base", groundZ), ("top", canopyZ)] {
                    guard let texture = CityMap.texture("city_\(layer)_\(row)_\(column)") else { continue }
                    let sprite = SKSpriteNode(texture: texture)
                    sprite.anchorPoint = CGPoint(x: 0, y: 1)
                    sprite.position = CGPoint(x: CGFloat(column) * chunk, y: height - CGFloat(row) * chunk)
                    sprite.zPosition = z
                    world.addChild(sprite)
                    if layer == "top" { canopies.append(sprite) }
                }
            }
        }
        return canopies
    }

    func cell(at point: CGPoint) -> (column: Int, row: Int) {
        (Int(floor(point.x / cellSize)), Int(floor((height - point.y) / cellSize)))
    }

    func center(column: Int, row: Int) -> CGPoint {
        CGPoint(x: (CGFloat(column) + 0.5) * cellSize, y: height - (CGFloat(row) + 0.5) * cellSize)
    }

    private func flags(column: Int, row: Int) -> UInt8 {
        guard column >= 0, row >= 0, column < columns, row < rows else { return 1 }
        return cells[row * columns + column]
    }

    func isBlocked(column: Int, row: Int) -> Bool { flags(column: column, row: row) & 1 != 0 }

    func isBlocked(_ point: CGPoint) -> Bool {
        let c = cell(at: point)
        return isBlocked(column: c.column, row: c.row)
    }

    func isStreet(column: Int, row: Int) -> Bool { flags(column: column, row: row) & 2 != 0 }

    func isUnderCanopy(_ point: CGPoint) -> Bool {
        let c = cell(at: point)
        return flags(column: c.column, row: c.row) & 4 != 0
    }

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
        let steps = Int(hypot(b.x - a.x, b.y - a.y) / 6)
        guard steps > 1 else { return true }
        for step in 1..<steps {
            let t = CGFloat(step) / CGFloat(steps)
            if isBlocked(CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)) { return false }
        }
        return true
    }

    /// Breadth-first distances (in cells) from the target to every nearby open cell, for zombie navigation.
    func flowField(toward target: CGPoint, limit: Int32 = 90) -> [Int32] {
        var distances = [Int32](repeating: -1, count: columns * rows)
        let start = cell(at: target)
        guard !isBlocked(column: start.column, row: start.row) else { return distances }
        var queue = [start.row * columns + start.column]
        distances[queue[0]] = 0
        var head = 0
        while head < queue.count {
            let index = queue[head]
            head += 1
            let next = distances[index] + 1
            if next > limit { continue }
            let column = index % columns, row = index / columns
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

    func randomStreetPoint(awayFrom point: CGPoint, minimum: CGFloat) -> CGPoint? {
        for _ in 0..<300 {
            let candidate = CGPoint(x: CGFloat.random(in: 40...(width - 40)), y: CGFloat.random(in: 40...(height - 40)))
            let c = cell(at: candidate)
            if hypot(candidate.x - point.x, candidate.y - point.y) > minimum && isStreet(column: c.column, row: c.row)
                && !isBlocked(candidate, radius: 8) {
                return candidate
            }
        }
        return nil
    }
}
