import SwiftUI

struct UnlockOffer: Equatable {
    let island: Int
    let name: String
    let cost: [ItemCost]
}

/// Everything the SwiftUI interface shows, shared with the SpriteKit scene.
final class GameState: ObservableObject {
    let maxHearts = 5
    @Published var hearts = 5
    @Published private(set) var inventory: [ItemKind: Int] = [:]
    @Published var offer: UnlockOffer?
    @Published var showInventory = false
    @Published var isDown = false

    /// Set by the scene; called when the player taps Unlock.
    var onUnlock: ((Int) -> Void)?

    func count(_ item: ItemKind) -> Int { inventory[item] ?? 0 }

    func add(_ item: ItemKind, _ amount: Int = 1) {
        inventory[item] = count(item) + amount
    }

    func canAfford(_ cost: [ItemCost]) -> Bool {
        cost.allSatisfy { count($0.item) >= $0.amount }
    }

    func spend(_ cost: [ItemCost]) -> Bool {
        guard canAfford(cost) else { return false }
        for price in cost { inventory[price.item] = count(price.item) - price.amount }
        return true
    }

    func requestUnlock() {
        guard let offer = offer else { return }
        if canAfford(offer.cost) {
            onUnlock?(offer.island)
        } else {
            SoundBank.shared.play(.deny)
        }
    }

    /// Eating a berry heals one heart.
    func eatBerry() {
        guard count(.berry) > 0, hearts < maxHearts, !isDown else {
            SoundBank.shared.play(.deny)
            return
        }
        inventory[.berry] = count(.berry) - 1
        hearts += 1
        SoundBank.shared.play(.eat)
    }
}
