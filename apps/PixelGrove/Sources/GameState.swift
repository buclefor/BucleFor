import CoreGraphics
import Foundation

/// Values the SwiftUI interface shows; the game scene publishes them a few times per second.
final class GameState: ObservableObject {
    enum Phase {
        case title, playing, gameOver
    }

    @Published var phase = Phase.title
    @Published var health: CGFloat = 1
    @Published var kills = 0
    @Published var wave = 1
    @Published var streetName = ""
    @Published var waveBanner: String?
    /// Positions normalized to 0...1 over the whole map, with y pointing down.
    @Published var playerOnMap = CGPoint(x: 0.5, y: 0.5)
    @Published var zombiesOnMap: [CGPoint] = []

    var onStart: (() -> Void)?

    func start() {
        onStart?()
    }
}
