import Foundation

/// Everything needed to pick a game up again. The land itself is rebuilt from the seed.
struct SaveGame: Codable, Identifiable {
    var id = UUID()
    var name: String
    var seed: String
    var created = Date()
    var updated = Date()
    var appearance: Appearance
    var health: Int?
    var level: Int?
    var experience: Int?
    var inventory: [String: Int] = [:]
    var tools: [String: Int] = [:]
    var unlocked: [Int] = [0]
    var heroX: Double = 10
    var heroY: Double = -14
}

/// Saves live as small JSON files in the app's Documents folder, one per game.
enum SaveStore {
    private static var folder: URL {
        let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let url = documents.appendingPathComponent("Saves", isDirectory: true)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    private static func file(for id: UUID) -> URL {
        folder.appendingPathComponent(id.uuidString + ".json")
    }

    private static var encoder: JSONEncoder {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        return encoder
    }

    private static var decoder: JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }

    /// All saves, most recently played first.
    static func all() -> [SaveGame] {
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        return files.filter { $0.pathExtension == "json" }
            .compactMap { try? decoder.decode(SaveGame.self, from: Data(contentsOf: $0)) }
            .sorted { $0.updated > $1.updated }
    }

    static func write(_ save: SaveGame) {
        guard let data = try? encoder.encode(save) else { return }
        try? data.write(to: file(for: save.id), options: .atomic)
    }

    static func delete(_ save: SaveGame) {
        try? FileManager.default.removeItem(at: file(for: save.id))
    }
}
