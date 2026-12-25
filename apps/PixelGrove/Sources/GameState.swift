import CoreGraphics
import Foundation

/// Values the SwiftUI interface shows; the game scene publishes them a few times per second.
final class GameState: ObservableObject {
    @Published var health: CGFloat = 1
    @Published var isDead = false
}
