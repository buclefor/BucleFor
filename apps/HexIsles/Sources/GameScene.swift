import SpriteKit
import UIKit

private final class Resource {
    let kind: ResourceKind
    let island: Int
    let node: SKSpriteNode
    var health: Int

    init(kind: ResourceKind, island: Int, node: SKSpriteNode) {
        self.kind = kind
        self.island = island
        self.node = node
        health = kind.health
    }
}

private final class Slime {
    let node = SKNode()
    let body = SKSpriteNode()
    let frames: [SKTexture]
    let island: Int
    let tier: Int
    var health: CGFloat
    var phase = CGFloat.random(in: 0...1)
    var hop = CGVector.zero
    var knockback = CGVector.zero

    init(island: Int, tier: Int) {
        self.island = island
        self.tier = tier
        health = 2 + CGFloat(tier)
        frames = Art.frames("slimes", frameWidth: 22, frameHeight: 18, row: min(tier, 6))
    }

    var hopRate: CGFloat { 1.1 + CGFloat(tier) * 0.12 }
    var speed: CGFloat { 62 + CGFloat(tier) * 8 }
}

private final class DropNode {
    let item: ItemKind
    let node = SKNode()
    let icon: SKSpriteNode
    var age: CGFloat = 0
    var flying = false
    var flySpeed: CGFloat = 60

    init(item: ItemKind) {
        self.item = item
        icon = SKSpriteNode(texture: Art.texture(item.textureName))
    }
}

final class GameScene: SKScene {
    private let state: GameState
    private let world = SKNode()
    private let cameraNode = SKCameraNode()

    // Hero
    private let hero = SKNode()
    private let heroFlip = SKNode()
    private let heroBody = SKSpriteNode()
    private let pickaxe = SKSpriteNode(texture: Art.texture("pickaxe"))
    private let heroFrames = Art.frames("hero", frameWidth: 24, frameHeight: 24)
    private let maxSpeed: CGFloat = 72
    private var velocity = CGVector.zero
    private var moveInput = CGVector.zero
    private var walkDistance: CGFloat = 0
    private var idleClock: CGFloat = 0
    private var facingRight = true
    private var actionCooldown: CGFloat = 0
    private var invulnerable: CGFloat = 0
    private var isDown = false

    // World
    private var unlocked: Set<Int> = [0]
    private var islandSprites: [SKSpriteNode] = []
    private var lockSprites: [Int: SKSpriteNode] = [:]
    private var bridges: [Int: (a: Int, b: Int)] = [:]
    private var resources: [Resource] = []
    private var slimes: [Slime] = []
    private var drops: [DropNode] = []
    private var regrowTimers: [Int: CGFloat] = [:]
    private var slimeTimers: [Int: CGFloat] = [:]
    private var waveTimer: CGFloat = 0
    private var offerTimer: CGFloat = 0
    private var shake: CGFloat = 0

    // Controls
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickRing = SKShapeNode(circleOfRadius: 26)
    private let joystickKnob = SKShapeNode(circleOfRadius: 10)

    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let tapHaptic = UIImpactFeedbackGenerator(style: .light)
    private let hurtHaptic = UIImpactFeedbackGenerator(style: .medium)

    init(size: CGSize, state: GameState) {
        self.state = state
        super.init(size: size)
        scaleMode = .resizeFill
    }

    required init?(coder aDecoder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    // MARK: - Setup

    override func didMove(to view: SKView) {
        guard !isSetUp else { return }
        isSetUp = true
        backgroundColor = UIColor(red: 0.36, green: 0.76, blue: 0.94, alpha: 1)
        addChild(world)
        addChild(cameraNode)
        camera = cameraNode

        for index in 0..<World.islandCount {
            let sprite = SKSpriteNode(texture: Art.texture("island_\(index)"))
            // The hexagon's centre sits 120 px below the top of the 211x254 image.
            sprite.anchorPoint = CGPoint(x: 0.5, y: 1 - 120.0 / 254.0)
            sprite.position = World.center(of: index)
            sprite.zPosition = 1
            world.addChild(sprite)
            islandSprites.append(sprite)
            if index != 0 {
                sprite.color = UIColor(red: 0.2, green: 0.28, blue: 0.5, alpha: 1)
                sprite.colorBlendFactor = 0.72
                sprite.alpha = 0.55
                let lock = SKSpriteNode(texture: Art.texture("ui_lock"))
                lock.position = CGPoint(x: sprite.position.x, y: sprite.position.y + 6)
                lock.zPosition = 400
                lock.run(.repeatForever(.sequence([
                    .moveBy(x: 0, y: 4, duration: 0.8),
                    .moveBy(x: 0, y: -4, duration: 0.8),
                ])))
                world.addChild(lock)
                lockSprites[index] = lock
            }
        }

        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        hero.addChild(shadow)
        hero.addChild(heroFlip)
        heroBody.anchorPoint = CGPoint(x: 0.5, y: 1.5 / 24)
        heroBody.size = CGSize(width: 24, height: 24)
        heroFlip.addChild(heroBody)
        pickaxe.anchorPoint = CGPoint(x: 3.5 / 16, y: 2.5 / 16)
        pickaxe.position = CGPoint(x: 4, y: 7)
        pickaxe.zPosition = 0.1
        heroFlip.addChild(pickaxe)
        hero.position = CGPoint(x: 0, y: -16)
        world.addChild(hero)

        for node in [joystickRing, joystickKnob] {
            node.zPosition = 950
            node.alpha = 0
            cameraNode.addChild(node)
        }
        joystickRing.strokeColor = UIColor(white: 1, alpha: 0.55)
        joystickRing.lineWidth = 1.5
        joystickRing.fillColor = UIColor(white: 1, alpha: 0.12)
        joystickKnob.strokeColor = .clear
        joystickKnob.fillColor = UIColor(white: 1, alpha: 0.6)

        populate(island: 0, animated: false)
        state.onUnlock = { [weak self] island in self?.unlock(island) }
        layout()
        cameraNode.position = hero.position
        heroBody.texture = heroFrames[0]
        SoundBank.shared.startMusic()
    }

    override func didChangeSize(_ oldSize: CGSize) {
        guard isSetUp else { return }
        layout()
    }

    private func layout() {
        // Whole device pixels per art pixel keep the pixel art crisp; about 230 art pixels fit vertically.
        let screenScale = view?.contentScaleFactor ?? UIScreen.main.scale
        let pixelsPerArtPixel = max(1, (min(size.width, size.height) * screenScale / 230).rounded())
        cameraNode.setScale(screenScale / pixelsPerArtPixel)
    }

    private func depth(_ y: CGFloat) -> CGFloat { 100 - y * 0.05 }

    // MARK: - Loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        if !isDown {
            updateHero(dt)
            updateAction(dt)
        }
        updateSlimes(dt)
        updateDrops(dt)
        updateRegrowth(dt)
        updateWaves(dt)
        updateCamera(dt)
        offerTimer -= dt
        if offerTimer <= 0 {
            offerTimer = 0.15
            updateOffer()
        }
    }

    // MARK: - Walking

    private func isWalkable(_ point: CGPoint) -> Bool {
        for island in unlocked where World.isInside(point, island: island, inset: 8) { return true }
        for bridge in bridges.values where isOnBridge(point, from: bridge.a, to: bridge.b) { return true }
        return false
    }

    private func isOnBridge(_ point: CGPoint, from a: Int, to b: Int) -> Bool {
        let p = World.center(of: a)
        let q = World.center(of: b)
        let length = hypot(q.x - p.x, q.y - p.y)
        let ux = (q.x - p.x) / length
        let uy = (q.y - p.y) / length
        let rx = point.x - p.x
        let ry = point.y - p.y
        let along = rx * ux + ry * uy
        let across = abs(rx * uy - ry * ux)
        return across <= 5 && along >= 0 && along <= length
    }

    private func updateHero(_ dt: CGFloat) {
        // Ease toward the joystick so starts and stops feel soft.
        let target = CGVector(dx: moveInput.dx * maxSpeed, dy: moveInput.dy * maxSpeed)
        let blend = min(1, dt * 12)
        velocity.dx += (target.dx - velocity.dx) * blend
        velocity.dy += (target.dy - velocity.dy) * blend
        let start = hero.position
        var next = CGPoint(x: start.x + velocity.dx * dt, y: start.y + velocity.dy * dt)
        if !isWalkable(next) {
            // Slide along edges instead of stopping dead.
            let alongX = CGPoint(x: next.x, y: start.y)
            let alongY = CGPoint(x: start.x, y: next.y)
            if isWalkable(alongX) { next = alongX } else if isWalkable(alongY) { next = alongY } else { next = start }
        }
        for resource in resources where resource.kind.radius > 0 {
            let dx = next.x - resource.node.position.x
            let dy = (next.y - resource.node.position.y) * 1.6
            let distance = hypot(dx, dy)
            let minimum = resource.kind.radius + 4
            if distance < minimum && distance > 0.01 {
                let pushed = CGPoint(x: resource.node.position.x + dx / distance * minimum,
                                     y: resource.node.position.y + dy / distance * minimum / 1.6)
                if isWalkable(pushed) { next = pushed }
            }
        }
        hero.position = next
        let moved = hypot(next.x - start.x, next.y - start.y)
        walkDistance += moved

        if moved > 0.15 {
            heroBody.texture = heroFrames[2 + Int(walkDistance / 6) % 4]
            idleClock = 0
        } else {
            idleClock += dt
            heroBody.texture = heroFrames[Int(idleClock * 2) % 2]
        }
        if actionCooldown <= 0.1, abs(velocity.dx) > 6 { facingRight = velocity.dx > 0 }
        heroFlip.xScale = facingRight ? 1 : -1
        hero.zPosition = depth(hero.position.y)

        if invulnerable > 0 {
            invulnerable -= dt
            heroBody.alpha = Int(invulnerable * 14) % 2 == 0 ? 0.35 : 1
        } else {
            heroBody.alpha = 1
        }
    }

    // MARK: - Automatic gathering and fighting

    private func updateAction(_ dt: CGFloat) {
        actionCooldown -= dt
        guard actionCooldown <= 0 else { return }
        let origin = hero.position

        var targetSlime: Slime?
        var bestSlime: CGFloat = 22
        for slime in slimes where slime.health > 0 {
            let d = hypot(slime.node.position.x - origin.x, slime.node.position.y - origin.y)
            if d < bestSlime { bestSlime = d; targetSlime = slime }
        }
        if let slime = targetSlime {
            swing(toward: slime.node.position) { [weak self, weak slime] in
                guard let self = self, let slime = slime, slime.health > 0 else { return }
                self.hit(slime)
            }
            return
        }

        var targetResource: Resource?
        var bestResource = CGFloat.greatestFiniteMagnitude
        for resource in resources where resource.health > 0 {
            let d = hypot(resource.node.position.x - origin.x, (resource.node.position.y - origin.y) * 1.3)
            if d < resource.kind.radius + 13, d < bestResource { bestResource = d; targetResource = resource }
        }
        if let resource = targetResource {
            swing(toward: resource.node.position) { [weak self, weak resource] in
                guard let self = self, let resource = resource, resource.health > 0 else { return }
                self.hit(resource)
            }
        }
    }

    private func swing(toward point: CGPoint, impact: @escaping () -> Void) {
        actionCooldown = 0.34
        facingRight = point.x >= hero.position.x
        heroFlip.xScale = facingRight ? 1 : -1
        pickaxe.removeAllActions()
        pickaxe.zRotation = 0
        SoundBank.shared.play(.swing, volume: 0.6)
        pickaxe.run(.sequence([
            .rotate(toAngle: 0.9, duration: 0.06),
            .rotate(toAngle: -1.4, duration: 0.06),
            .run(impact),
            .rotate(toAngle: 0, duration: 0.14),
        ]))
    }

    private func hit(_ resource: Resource) {
        resource.health -= 1
        let node = resource.node
        SoundBank.shared.play(resource.kind.isMineral ? .mine : .chop)
        tapHaptic.impactOccurred(intensity: 0.5)
        node.removeAction(forKey: "hit")
        node.xScale = 1
        node.yScale = 1
        node.run(.sequence([
            .group([.scaleX(to: 1.14, duration: 0.05), .scaleY(to: 0.88, duration: 0.05)]),
            .group([.scaleX(to: 0.94, duration: 0.06), .scaleY(to: 1.06, duration: 0.06)]),
            .group([.scaleX(to: 1, duration: 0.06), .scaleY(to: 1, duration: 0.06)]),
        ]), withKey: "hit")
        let top = CGPoint(x: node.position.x, y: node.position.y + node.size.height * 0.45)
        burst(at: top, color: resource.kind.particleColor, count: 4)
        guard resource.health <= 0 else { return }

        SoundBank.shared.play(.shatter, volume: 0.8)
        burst(at: top, color: resource.kind.particleColor, count: 10)
        resources.removeAll { $0 === resource }
        node.run(.sequence([.group([.scale(to: 0.2, duration: 0.14), .fadeOut(withDuration: 0.14)]), .removeFromParent()]))
        spawnDrops(resource.kind.drops, at: node.position)
    }

    private func hit(_ slime: Slime) {
        slime.health -= 1
        SoundBank.shared.play(.squish)
        tapHaptic.impactOccurred(intensity: 0.7)
        let dx = slime.node.position.x - hero.position.x
        let dy = slime.node.position.y - hero.position.y
        let length = max(1, hypot(dx, dy))
        slime.knockback = CGVector(dx: dx / length * 120, dy: dy / length * 120)
        slime.body.color = .red
        slime.body.colorBlendFactor = 0.7
        slime.body.run(.sequence([.wait(forDuration: 0.12), .colorize(withColorBlendFactor: 0, duration: 0.1)]))
        burst(at: CGPoint(x: slime.node.position.x, y: slime.node.position.y + 6), color: slimeColor(slime.tier), count: 4)
        guard slime.health <= 0 else { return }

        SoundBank.shared.play(.poof)
        burst(at: CGPoint(x: slime.node.position.x, y: slime.node.position.y + 6), color: slimeColor(slime.tier), count: 14)
        slimes.removeAll { $0 === slime }
        slime.node.run(.sequence([.group([.scaleX(to: 1.6, duration: 0.12), .scaleY(to: 0.3, duration: 0.12), .fadeOut(withDuration: 0.12)]), .removeFromParent()]))
        let coins = 1 + slime.tier / 2
        spawnDrops([Drop(item: .goo, amount: 1...1, chance: 1), Drop(item: .coin, amount: coins...coins + 1, chance: 1)], at: slime.node.position)
    }

    private func slimeColor(_ tier: Int) -> UIColor {
        let colors: [(CGFloat, CGFloat, CGFloat)] = [(0.47, 0.86, 0.43), (1, 0.55, 0.75), (1, 0.67, 0.31), (0.43, 0.7, 1), (0.94, 0.47, 0.35), (0.7, 0.47, 1), (0.24, 0.86, 0.82)]
        let c = colors[min(tier, colors.count - 1)]
        return UIColor(red: c.0, green: c.1, blue: c.2, alpha: 1)
    }

    // MARK: - Drops

    private func spawnDrops(_ table: [Drop], at origin: CGPoint) {
        for drop in table where CGFloat.random(in: 0...1) <= drop.chance {
            for _ in 0..<Int.random(in: drop.amount) {
                let item = DropNode(item: drop.item)
                item.node.position = origin
                item.node.zPosition = depth(origin.y) + 0.5
                let shadow = SKSpriteNode(texture: Art.texture("shadow"))
                shadow.setScale(0.55)
                item.node.addChild(shadow)
                item.icon.anchorPoint = CGPoint(x: 0.5, y: 0.1)
                item.node.addChild(item.icon)
                world.addChild(item.node)
                drops.append(item)

                let angle = CGFloat.random(in: 0...(2 * .pi))
                let distance = CGFloat.random(in: 9...18)
                var landing = CGPoint(x: origin.x + cos(angle) * distance, y: origin.y + sin(angle) * distance * 0.7)
                if !isWalkable(landing) { landing = origin }
                item.node.run(.move(to: landing, duration: 0.4))
                item.icon.run(.sequence([
                    .moveBy(x: 0, y: 14, duration: 0.2),
                    .moveBy(x: 0, y: -14, duration: 0.2),
                    .moveBy(x: 0, y: 3, duration: 0.08),
                    .moveBy(x: 0, y: -3, duration: 0.08),
                    .repeatForever(.sequence([.moveBy(x: 0, y: 2, duration: 0.5), .moveBy(x: 0, y: -2, duration: 0.5)])),
                ]))
            }
        }
    }

    private func updateDrops(_ dt: CGFloat) {
        let target = CGPoint(x: hero.position.x, y: hero.position.y + 6)
        var collected: [DropNode] = []
        for drop in drops {
            drop.age += dt
            let dx = target.x - drop.node.position.x
            let dy = target.y - drop.node.position.y
            let distance = hypot(dx, dy)
            if !drop.flying, !isDown, drop.age > 0.55, distance < 42 {
                drop.flying = true
                drop.node.removeAllActions()
                drop.icon.removeAllActions()
                drop.icon.position = .zero
            }
            guard drop.flying else { continue }
            drop.flySpeed += 420 * dt
            let step = min(distance, drop.flySpeed * dt)
            if distance < 4 {
                collected.append(drop)
            } else {
                drop.node.position = CGPoint(x: drop.node.position.x + dx / distance * step, y: drop.node.position.y + dy / distance * step)
                drop.node.zPosition = 300
            }
        }
        for drop in collected {
            drops.removeAll { $0 === drop }
            drop.node.removeFromParent()
            state.add(drop.item)
            SoundBank.shared.play(drop.item == .coin ? .coin : .pickup, volume: 0.7)
        }
    }

    // MARK: - Populating islands

    private func populate(island: Int, animated: Bool) {
        let biome = World.biomes[island]
        for i in 0..<biome.resourceCap {
            if animated {
                run(.sequence([.wait(forDuration: 0.35 + Double(i) * 0.08), .run { [weak self] in self?.spawnResource(on: island, animated: true) }]))
            } else {
                spawnResource(on: island, animated: false)
            }
        }
        for _ in 0..<biome.slimeCount { spawnSlime(on: island) }
    }

    private func randomPoint(on island: Int, inset: CGFloat) -> CGPoint {
        let c = World.center(of: island)
        for _ in 0..<40 {
            let p = CGPoint(x: c.x + .random(in: -World.apothem...World.apothem), y: c.y + .random(in: -World.radius...World.radius))
            if World.isInside(p, island: island, inset: inset) { return p }
        }
        return c
    }

    private func spawnResource(on island: Int, animated: Bool) {
        let biome = World.biomes[island]
        guard resources.filter({ $0.island == island }).count < biome.resourceCap else { return }
        let edges = World.edgeMidpoints(of: island)
        var spot: CGPoint?
        for _ in 0..<30 {
            let p = randomPoint(on: island, inset: 20)
            let clearOfOthers = resources.allSatisfy { hypot($0.node.position.x - p.x, $0.node.position.y - p.y) > 22 }
            let clearOfHero = hypot(hero.position.x - p.x, hero.position.y - p.y) > 26
            let clearOfBridges = edges.allSatisfy { hypot($0.x - p.x, $0.y - p.y) > 32 }
            if clearOfOthers && clearOfHero && clearOfBridges { spot = p; break }
        }
        guard let position = spot else { return }

        let total = biome.resources.reduce(0) { $0 + $1.weight }
        var roll = Int.random(in: 0..<total)
        var kind = biome.resources[0].kind
        for entry in biome.resources {
            if roll < entry.weight { kind = entry.kind; break }
            roll -= entry.weight
        }

        let texture = Art.texture(kind.textureName)
        let node = SKSpriteNode(texture: texture)
        node.anchorPoint = CGPoint(x: 0.5, y: 2.5 / texture.size().height)
        node.position = position
        node.zPosition = depth(position.y)
        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        shadow.zPosition = -0.01
        shadow.setScale(texture.size().width / 20)
        node.addChild(shadow)
        world.addChild(node)
        resources.append(Resource(kind: kind, island: island, node: node))
        if animated {
            node.setScale(0)
            node.run(.sequence([.scale(to: 1.15, duration: 0.12), .scale(to: 1, duration: 0.08)]))
        }
    }

    private func spawnSlime(on island: Int) {
        let slime = Slime(island: island, tier: World.biomes[island].slimeTier)
        var position = randomPoint(on: island, inset: 22)
        for _ in 0..<10 where hypot(position.x - hero.position.x, position.y - hero.position.y) < 70 {
            position = randomPoint(on: island, inset: 22)
        }
        slime.node.position = position
        slime.body.anchorPoint = CGPoint(x: 0.5, y: 1.5 / 18)
        slime.body.size = CGSize(width: 22, height: 18)
        slime.body.texture = slime.frames[0]
        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        shadow.zPosition = -0.01
        slime.node.addChild(shadow)
        slime.node.addChild(slime.body)
        slime.node.setScale(0)
        slime.node.run(.sequence([.wait(forDuration: 0.3), .scale(to: 1, duration: 0.2)]))
        world.addChild(slime.node)
        slimes.append(slime)
    }

    private func updateRegrowth(_ dt: CGFloat) {
        for island in unlocked {
            let biome = World.biomes[island]
            regrowTimers[island, default: 0] += dt
            if regrowTimers[island, default: 0] > 3.2 {
                regrowTimers[island] = 0
                spawnResource(on: island, animated: true)
            }
            if slimes.filter({ $0.island == island }).count < biome.slimeCount {
                slimeTimers[island, default: 0] += dt
                if slimeTimers[island, default: 0] > 9 {
                    slimeTimers[island] = 0
                    spawnSlime(on: island)
                }
            }
        }
    }

    // MARK: - Slimes

    private func updateSlimes(_ dt: CGFloat) {
        for slime in slimes where slime.health > 0 {
            slime.phase += dt * slime.hopRate
            if slime.phase >= 1 {
                slime.phase -= 1
                let dx = hero.position.x - slime.node.position.x
                let dy = hero.position.y - slime.node.position.y
                let distance = hypot(dx, dy)
                if !isDown, distance < 110, distance > 1 {
                    slime.hop = CGVector(dx: dx / distance, dy: dy / distance)
                } else if Bool.random() {
                    let angle = CGFloat.random(in: 0...(2 * .pi))
                    slime.hop = CGVector(dx: cos(angle), dy: sin(angle))
                } else {
                    slime.hop = .zero
                }
            }
            let frame: Int
            switch slime.phase {
            case ..<0.45: frame = 0
            case ..<0.55: frame = 1
            case ..<0.85: frame = 2
            default: frame = 3
            }
            slime.body.texture = slime.frames[frame]

            var motion = CGVector(dx: slime.knockback.dx * dt, dy: slime.knockback.dy * dt)
            slime.knockback.dx *= max(0, 1 - dt * 9)
            slime.knockback.dy *= max(0, 1 - dt * 9)
            if frame == 2 {
                motion.dx += slime.hop.dx * slime.speed * dt
                motion.dy += slime.hop.dy * slime.speed * dt
            }
            let next = CGPoint(x: slime.node.position.x + motion.dx, y: slime.node.position.y + motion.dy)
            if World.isInside(next, island: slime.island, inset: 12) { slime.node.position = next }
            slime.node.zPosition = depth(slime.node.position.y)

            if !isDown, invulnerable <= 0 {
                let d = hypot(hero.position.x - slime.node.position.x, (hero.position.y - slime.node.position.y) * 1.3)
                if d < 11 { hurtHero(from: slime.node.position) }
            }
        }
    }

    private func hurtHero(from source: CGPoint) {
        state.hearts = max(0, state.hearts - 1)
        invulnerable = 1.2
        shake = 0.25
        SoundBank.shared.play(.hurt)
        hurtHaptic.impactOccurred()
        let dx = hero.position.x - source.x
        let dy = hero.position.y - source.y
        let length = max(1, hypot(dx, dy))
        velocity = CGVector(dx: dx / length * 170, dy: dy / length * 170)
        heroBody.color = .red
        heroBody.colorBlendFactor = 0.6
        heroBody.run(.sequence([.wait(forDuration: 0.15), .colorize(withColorBlendFactor: 0, duration: 0.15)]))
        if state.hearts <= 0 { knockOut() }
    }

    private func knockOut() {
        isDown = true
        state.isDown = true
        moveInput = .zero
        velocity = .zero
        joystickTouch = nil
        for node in [joystickRing, joystickKnob] { node.alpha = 0 }
        hero.run(.sequence([
            .group([.scaleY(to: 0.2, duration: 0.25), .fadeOut(withDuration: 0.4)]),
            .wait(forDuration: 1.6),
            .run { [weak self] in
                guard let self = self else { return }
                self.hero.position = CGPoint(x: 0, y: -16)
                self.cameraNode.position = self.hero.position
                self.state.hearts = self.state.maxHearts
                self.invulnerable = 1.5
                self.isDown = false
                self.state.isDown = false
            },
            .group([.scaleY(to: 1, duration: 0.25), .fadeIn(withDuration: 0.25)]),
        ]))
    }

    // MARK: - Unlocking islands

    private func updateOffer() {
        var offer: UnlockOffer?
        if !isDown {
            search: for island in unlocked {
                for neighbor in World.neighbors(of: island) where !unlocked.contains(neighbor) {
                    let edge = World.edgeMidpoint(of: island, toward: neighbor)
                    if hypot(edge.x - hero.position.x, edge.y - hero.position.y) < 46 {
                        let biome = World.biomes[neighbor]
                        offer = UnlockOffer(island: neighbor, name: biome.name, cost: biome.cost)
                        break search
                    }
                }
            }
        }
        if state.offer != offer { state.offer = offer }
    }

    private func unlock(_ island: Int) {
        guard !unlocked.contains(island), state.spend(World.biomes[island].cost) else { return }
        unlocked.insert(island)
        state.offer = nil
        SoundBank.shared.play(.unlock, pitchJitter: 0)
        hurtHaptic.impactOccurred()

        let sprite = islandSprites[island]
        sprite.run(.group([
            .colorize(withColorBlendFactor: 0, duration: 0.8),
            .fadeAlpha(to: 1, duration: 0.8),
        ]))
        if let lock = lockSprites.removeValue(forKey: island) {
            lock.removeAllActions()
            lock.run(.sequence([.group([.scale(to: 2, duration: 0.25), .fadeOut(withDuration: 0.25)]), .removeFromParent()]))
        }
        for neighbor in World.neighbors(of: island) where unlocked.contains(neighbor) {
            addBridge(island, neighbor)
        }
        let c = World.center(of: island)
        for i in 0..<5 {
            let colors: [UIColor] = [.white, .yellow, .systemPink, .cyan, .orange]
            run(.sequence([.wait(forDuration: Double(i) * 0.12), .run { [weak self] in
                guard let self = self else { return }
                let p = CGPoint(x: c.x + .random(in: -60...60), y: c.y + .random(in: -50...50))
                self.burst(at: p, color: colors[i], count: 12)
            }]))
        }
        populate(island: island, animated: true)
    }

    private func addBridge(_ a: Int, _ b: Int) {
        let key = min(a, b) * 10 + max(a, b)
        guard bridges[key] == nil else { return }
        bridges[key] = (a: a, b: b)
        let p = World.center(of: a)
        let q = World.center(of: b)
        var angle = Int((atan2(q.y - p.y, q.x - p.x) * 180 / .pi).rounded())
        angle = ((angle % 180) + 180) % 180
        let sprite = SKSpriteNode(texture: Art.texture("bridge_\(angle)"))
        sprite.position = CGPoint(x: (p.x + q.x) / 2, y: (p.y + q.y) / 2)
        sprite.zPosition = 5
        sprite.setScale(0)
        sprite.run(.sequence([.wait(forDuration: 0.3), .scale(to: 1.1, duration: 0.15), .scale(to: 1, duration: 0.08)]))
        world.addChild(sprite)
    }

    // MARK: - Effects

    private func burst(at point: CGPoint, color: UIColor, count: Int) {
        for _ in 0..<count {
            let particle = SKSpriteNode(color: color, size: CGSize(width: 2, height: 2))
            particle.position = point
            particle.zPosition = 320
            world.addChild(particle)
            let angle = CGFloat.random(in: 0...(2 * .pi))
            let distance = CGFloat.random(in: 6...16)
            particle.run(.sequence([
                .group([
                    .moveBy(x: cos(angle) * distance, y: sin(angle) * distance + 6, duration: 0.35),
                    .sequence([.wait(forDuration: 0.2), .fadeOut(withDuration: 0.2)]),
                ]),
                .removeFromParent(),
            ]))
        }
    }

    private func updateWaves(_ dt: CGFloat) {
        waveTimer -= dt
        guard waveTimer <= 0 else { return }
        waveTimer = 0.08
        let visible = CGSize(width: size.width * cameraNode.xScale, height: size.height * cameraNode.yScale)
        let sparkle = SKSpriteNode(color: UIColor(white: 1, alpha: 0.7), size: CGSize(width: CGFloat(Int.random(in: 3...6)), height: 1))
        sparkle.position = CGPoint(x: cameraNode.position.x + .random(in: -visible.width / 2...visible.width / 2),
                                   y: cameraNode.position.y + .random(in: -visible.height / 2...visible.height / 2))
        sparkle.zPosition = 0.5
        sparkle.alpha = 0
        world.addChild(sparkle)
        sparkle.run(.sequence([
            .group([.fadeIn(withDuration: 0.5), .moveBy(x: 3, y: 0, duration: 0.5)]),
            .group([.fadeOut(withDuration: 0.7), .moveBy(x: 3, y: 0, duration: 0.7)]),
            .removeFromParent(),
        ]))
    }

    private func updateCamera(_ dt: CGFloat) {
        let target = CGPoint(x: hero.position.x, y: hero.position.y + 10)
        let blend = min(1, dt * 5)
        var position = CGPoint(x: cameraNode.position.x + (target.x - cameraNode.position.x) * blend,
                               y: cameraNode.position.y + (target.y - cameraNode.position.y) * blend)
        if shake > 0 {
            shake -= dt
            position.x += .random(in: -2...2)
            position.y += .random(in: -2...2)
        }
        cameraNode.position = position
    }

    // MARK: - Touch controls (drag anywhere)

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard !isDown, joystickTouch == nil, let touch = touches.first else { return }
        let point = touch.location(in: cameraNode)
        joystickTouch = touch
        joystickOrigin = point
        for node in [joystickRing, joystickKnob] {
            node.removeAllActions()
            node.position = point
            node.alpha = 1
        }
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = joystickTouch, touches.contains(touch) else { return }
        let point = touch.location(in: cameraNode)
        var offset = CGVector(dx: point.x - joystickOrigin.x, dy: point.y - joystickOrigin.y)
        let length = hypot(offset.dx, offset.dy)
        let radius: CGFloat = 26
        if length > radius { offset = CGVector(dx: offset.dx / length * radius, dy: offset.dy / length * radius) }
        joystickKnob.position = CGPoint(x: joystickOrigin.x + offset.dx, y: joystickOrigin.y + offset.dy)
        moveInput = length < 2 ? .zero : CGVector(dx: offset.dx / radius, dy: offset.dy / radius)
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = joystickTouch, touches.contains(touch) else { return }
        joystickTouch = nil
        moveInput = .zero
        for node in [joystickRing, joystickKnob] { node.run(.fadeOut(withDuration: 0.15)) }
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        touchesEnded(touches, with: event)
    }
}
