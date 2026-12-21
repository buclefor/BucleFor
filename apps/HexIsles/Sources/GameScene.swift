import SpriteKit
import UIKit

private final class Resource {
    let kind: ResourceKind
    let tile: Int
    let node: SKSpriteNode
    var health: Int

    init(kind: ResourceKind, tile: Int, node: SKSpriteNode) {
        self.kind = kind
        self.tile = tile
        self.node = node
        health = kind.health
    }
}

private final class Slime {
    let node = SKNode()
    let body = SKSpriteNode()
    let frames: [SKTexture]
    let tile: Int
    let tier: Int
    let color: UIColor
    var health: CGFloat
    let maxHealth: CGFloat
    var phase = CGFloat.random(in: 0...1)
    var hop = CGVector.zero
    var knockback = CGVector.zero

    init(tile: Int, tier: Int, biome: Biome) {
        self.tile = tile
        self.tier = tier
        color = biome.slimeColor
        health = 2 + CGFloat(tier)
        maxHealth = health
        frames = Art.frames("slimes", frameWidth: 22, frameHeight: 18, row: biome.slimeRow)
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

    // Hero: 8 rows of directions (0 faces the camera, 2 faces right), columns idle 0-1 and walk 2-5.
    private let hero = SKNode()
    private let heroBody = SKSpriteNode()
    private let heroFrames: [[SKTexture]] = (0..<8).map { Art.frames("hero", frameWidth: 40, frameHeight: 40, row: $0) }
    /// Attack frames: [direction][3 swing phases (wind-up, mid, strike) for each tool and level].
    private let attackFrames: [[SKTexture]] = (0..<8).map { Art.frames("hero_attack", frameWidth: 40, frameHeight: 40, row: $0) }
    private let slashFrames: [[SKTexture]] = (0..<8).map { Art.frames("slash", frameWidth: 80, frameHeight: 80, row: $0) }
    private var attackClock: CGFloat = 1
    private var attackColumn = 0
    private let maxSpeed: CGFloat = 76
    private let spawnPoint = CGPoint(x: 10, y: -14)
    private var velocity = CGVector.zero
    private var moveInput = CGVector.zero
    private var walkDistance: CGFloat = 0
    private var idleClock: CGFloat = 0
    private var facing = 0
    private var actionCooldown: CGFloat = 0
    private var invulnerable: CGFloat = 0
    private var isDown = false

    // World
    private var unlocked: Set<Int>
    private let landRenderer: LandRenderer
    private var firstLand: LandRenderer.Result?
    private var landSprite = SKSpriteNode()
    private var landMask: [Bool] = []
    private var biomeMap: [UInt8] = []
    private var isRebuildingLand = false
    private var publishTimer: CGFloat = 0
    private var ghosts: [Int: SKSpriteNode] = [:]
    private var lockSigns: [Int: SKSpriteNode] = [:]
    private var resources: [Resource] = []
    private var slimes: [Slime] = []
    private var drops: [DropNode] = []
    private var regrowTimers: [Int: CGFloat] = [:]
    private var slimeTimers: [Int: CGFloat] = [:]
    private var waveTimer: CGFloat = 0
    private var offerTimer: CGFloat = 0
    private var shake: CGFloat = 0
    private var hintTimer: CGFloat = 0
    private var musicTimer: CGFloat = 0
    private var musicCandidate: Biome?
    private var musicCandidateTime: CGFloat = 0

    // The campfire on the home tile heals the hero nearby.
    private let campfire = SKSpriteNode()
    private let campfirePosition = CGPoint(x: 46, y: 24)
    private var healTimer: CGFloat = 0

    // The merchant's stall and the forge stand on the home tile too.
    private let shopPosition = CGPoint(x: -88, y: 44)
    private let forgePosition = CGPoint(x: 100, y: 70)
    /// Buildings: where they stand, how big they are to bump into, and how much room to keep clear around them.
    private var landmarks: [(point: CGPoint, radius: CGFloat, clearance: CGFloat)] {
        [(campfirePosition, 9, 44), (shopPosition, 24, 56), (forgePosition, 21, 52)]
    }

    // Controls
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickRing = SKShapeNode(circleOfRadius: 26)
    private let joystickKnob = SKShapeNode(circleOfRadius: 10)

    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let tapHaptic = UIImpactFeedbackGenerator(style: .light)
    private let hurtHaptic = UIImpactFeedbackGenerator(style: .medium)

    init(size: CGSize, state: GameState, renderer: LandRenderer, land: LandRenderer.Result) {
        self.state = state
        landRenderer = renderer
        firstLand = land
        unlocked = state.unlockedTiles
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

        if let result = firstLand { apply(result, animated: false) }
        firstLand = nil
        for index in 0..<World.tileCount where !unlocked.contains(index) {
            let ghost = SKSpriteNode(texture: Art.texture("tile_ghost"))
            ghost.position = World.center(of: index)
            ghost.zPosition = 1
            world.addChild(ghost)
            ghosts[index] = ghost
        }
        refreshLocks()

        campfire.anchorPoint = CGPoint(x: 0.5, y: 2.5 / 30)
        campfire.size = CGSize(width: 26, height: 30)
        campfire.position = campfirePosition
        campfire.zPosition = depth(campfirePosition.y)
        campfire.run(.repeatForever(.animate(with: Art.frames("campfire", frameWidth: 26, frameHeight: 30), timePerFrame: 0.14)))
        let glow = SKShapeNode(circleOfRadius: 30)
        glow.fillColor = UIColor(red: 1, green: 0.6, blue: 0.2, alpha: 0.16)
        glow.strokeColor = .clear
        glow.blendMode = .add
        glow.position = CGPoint(x: 0, y: 10)
        glow.zPosition = -0.02
        glow.run(.repeatForever(.sequence([.scale(to: 1.1, duration: 0.5), .scale(to: 0.94, duration: 0.5)])))
        campfire.addChild(glow)
        world.addChild(campfire)

        let stall = SKSpriteNode(texture: Art.texture("stall"))
        stall.anchorPoint = CGPoint(x: 0.5, y: 2.5 / 46)
        stall.position = shopPosition
        stall.zPosition = depth(shopPosition.y)
        world.addChild(stall)
        let merchant = SKSpriteNode(texture: Art.frames("merchant", frameWidth: 40, frameHeight: 40)[0])
        merchant.anchorPoint = CGPoint(x: 0.5, y: 4.5 / 40)
        merchant.position = CGPoint(x: shopPosition.x, y: shopPosition.y + 12)
        merchant.zPosition = depth(merchant.position.y)
        merchant.run(.repeatForever(.animate(with: Art.frames("merchant", frameWidth: 40, frameHeight: 40), timePerFrame: 0.5)))
        world.addChild(merchant)

        let forge = SKSpriteNode(texture: Art.frames("forge", frameWidth: 50, frameHeight: 44)[0])
        forge.anchorPoint = CGPoint(x: 0.5, y: 2.5 / 44)
        forge.position = forgePosition
        forge.zPosition = depth(forgePosition.y)
        forge.run(.repeatForever(.animate(with: Art.frames("forge", frameWidth: 50, frameHeight: 44), timePerFrame: 0.18)))
        world.addChild(forge)

        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        hero.addChild(shadow)
        heroBody.anchorPoint = CGPoint(x: 0.5, y: 4.5 / 40)
        heroBody.size = CGSize(width: 40, height: 40)
        hero.addChild(heroBody)
        hero.position = isWalkable(state.heroPosition) ? state.heroPosition : spawnPoint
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

        for tile in unlocked.sorted() { populate(tile: tile, animated: false) }
        state.onUnlock = { [weak self] tile in self?.unlock(tile) }
        layout()
        cameraNode.position = hero.position
        heroBody.texture = heroFrames[0][0]
        SoundBank.shared.playMusic(for: biome(at: hero.position), fade: 1.5)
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

    private static func direction(of vector: CGVector) -> Int {
        (Int((atan2(vector.dx, -vector.dy) / (.pi / 4)).rounded()) + 8) % 8
    }

    // MARK: - Loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        if !isDown {
            updateHero(dt)
            updateAction(dt)
            updateCampfire(dt)
        }
        updateSlimes(dt)
        updateDrops(dt)
        updateRegrowth(dt)
        updateWaves(dt)
        updateCamera(dt)
        updateMusic(dt)
        offerTimer -= dt
        if offerTimer <= 0 {
            offerTimer = 0.15
            updateOffer()
        }
    }

    // MARK: - Walking

    private func isLand(_ point: CGPoint) -> Bool {
        let p = LandRenderer.pixel(of: point)
        guard p.x >= 0, p.y >= 0, p.x < LandRenderer.width, p.y < LandRenderer.height, !landMask.isEmpty else { return false }
        return landMask[p.y * LandRenderer.width + p.x]
    }

    /// The music follows the ground under the hero, once it has stayed the same for a moment.
    private func updateMusic(_ dt: CGFloat) {
        musicTimer -= dt
        guard musicTimer <= 0 else { return }
        musicTimer = 0.4
        let here = biome(at: hero.position)
        if here != musicCandidate {
            musicCandidate = here
            musicCandidateTime = 0
        } else {
            musicCandidateTime += 0.4
            if musicCandidateTime >= 1.2 { SoundBank.shared.playMusic(for: here) }
        }
    }

    private func biome(at point: CGPoint) -> Biome {
        let p = LandRenderer.pixel(of: point)
        guard p.x >= 0, p.y >= 0, p.x < LandRenderer.width, p.y < LandRenderer.height, !biomeMap.isEmpty else { return .meadow }
        return Biome(rawValue: Int(biomeMap[p.y * LandRenderer.width + p.x])) ?? .meadow
    }

    /// Shows a freshly built coast; when new land rises it fades in over the old one.
    private func apply(_ result: LandRenderer.Result, animated: Bool) {
        landMask = result.land
        biomeMap = result.biome
        let texture = SKTexture(cgImage: result.image)
        texture.filteringMode = .nearest
        let sprite = SKSpriteNode(texture: texture)
        sprite.anchorPoint = CGPoint(x: 0, y: 1)
        sprite.position = CGPoint(x: -CGFloat(LandRenderer.width) / 2, y: CGFloat(LandRenderer.height) / 2)
        sprite.zPosition = 2
        world.addChild(sprite)
        let old = landSprite
        landSprite = sprite
        if animated {
            sprite.alpha = 0
            sprite.run(.fadeIn(withDuration: 0.7))
            old.run(.sequence([.wait(forDuration: 0.7), .removeFromParent()]))
        } else {
            old.removeFromParent()
        }
        state.mapImage = UIImage(cgImage: result.image)
        state.unlockedTiles = unlocked
    }

    /// The hero's feet need a little room on every side, but joined tiles have no border between them.
    private func isWalkable(_ point: CGPoint) -> Bool {
        isLand(point)
            && isLand(CGPoint(x: point.x + 6, y: point.y))
            && isLand(CGPoint(x: point.x - 6, y: point.y))
            && isLand(CGPoint(x: point.x, y: point.y + 4))
            && isLand(CGPoint(x: point.x, y: point.y - 5))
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
            // Slide along coasts instead of stopping dead.
            let alongX = CGPoint(x: next.x, y: start.y)
            let alongY = CGPoint(x: start.x, y: next.y)
            if isWalkable(alongX) { next = alongX } else if isWalkable(alongY) { next = alongY } else { next = start }
        }
        let obstacles = resources.filter { $0.kind.radius > 0 }.map { ($0.node.position, $0.kind.radius) } + landmarks.map { ($0.point, $0.radius) }
        for (center, radius) in obstacles {
            let dx = next.x - center.x
            let dy = (next.y - center.y) * 1.6
            let distance = hypot(dx, dy)
            let minimum = radius + 4
            if distance < minimum && distance > 0.01 {
                let pushed = CGPoint(x: center.x + dx / distance * minimum, y: center.y + dy / distance * minimum / 1.6)
                if isWalkable(pushed) { next = pushed }
            }
        }
        hero.position = next
        let moved = hypot(next.x - start.x, next.y - start.y)
        walkDistance += moved

        // Face where we walk, unless a swing just turned us toward a target.
        if actionCooldown <= 0.1, hypot(velocity.dx, velocity.dy) > 8 {
            facing = GameScene.direction(of: velocity)
        }
        if attackClock < 0.26 {
            attackClock += dt
            let phase = attackClock < 0.06 ? 0 : (attackClock < 0.11 ? 1 : 2)
            let row = attackFrames[facing]
            heroBody.texture = row[min(row.count - 1, attackColumn + phase)]
        } else if moved > 0.15 {
            heroBody.texture = heroFrames[facing][2 + Int(walkDistance / 6) % 4]
            idleClock = 0
        } else {
            idleClock += dt
            heroBody.texture = heroFrames[facing][Int(idleClock * 2) % 2]
        }
        hero.zPosition = depth(hero.position.y)

        publishTimer += dt
        if publishTimer > 0.1 {
            publishTimer = 0
            state.heroPosition = hero.position
            let tile = World.tile(at: hero.position)
            if state.currentTile != tile { state.currentTile = tile }
        }

        if invulnerable > 0 {
            invulnerable -= dt
            heroBody.alpha = Int(invulnerable * 14) % 2 == 0 ? 0.35 : 1
        } else {
            heroBody.alpha = 1
        }
    }

    private func updateCampfire(_ dt: CGFloat) {
        let distance = hypot(hero.position.x - campfirePosition.x, hero.position.y - campfirePosition.y)
        guard distance < 38, state.hearts < state.maxHearts else {
            healTimer = 0
            return
        }
        healTimer += dt
        if healTimer > 1 {
            healTimer = 0
            state.hearts += 1
            SoundBank.shared.play(.heal, pitchJitter: 0)
            burst(at: CGPoint(x: hero.position.x, y: hero.position.y + 18), color: UIColor(red: 1, green: 0.42, blue: 0.55, alpha: 1), count: 8)
        }
    }

    // MARK: - Automatic gathering and fighting

    private func updateAction(_ dt: CGFloat) {
        actionCooldown -= dt
        guard actionCooldown <= 0 else { return }
        let origin = hero.position

        // Slimes come first; every slime within reach takes the same blow.
        let reachableSlimes = slimes.filter { $0.health > 0 && hypot($0.node.position.x - origin.x, $0.node.position.y - origin.y) < 24 }
        if let nearest = reachableSlimes.min(by: { distance(to: $0.node.position) < distance(to: $1.node.position) }) {
            swing(toward: nearest.node.position, with: .sword) { [weak self] in
                guard let self = self else { return }
                for slime in reachableSlimes where slime.health > 0 { self.hit(slime) }
            }
            return
        }

        // Otherwise hit every rock or plant in reach that the nearest one's tool works on.
        // Veins that need a better pickaxe are left alone, with a hint now and then.
        let inReach = resources.filter { $0.health > 0 && reach(to: $0) < $0.kind.radius + 14 }
        let pickaxe = state.level(of: .pickaxe)
        let reachable = inReach.filter { $0.kind.requiredLevel <= pickaxe }
        hintTimer -= dt
        if hintTimer <= 0, let tough = inReach.first(where: { $0.kind.requiredLevel > pickaxe }), reachable.isEmpty {
            hintTimer = 2.5
            if case .ore(let ore) = tough.kind {
                state.show("\(ore.item.title) needs a level \(ore.pickaxeLevel) pickaxe")
            }
            SoundBank.shared.play(.deny, volume: 0.5)
        }
        guard let nearest = reachable.min(by: { reach(to: $0) < reach(to: $1) }) else { return }
        let tool = nearest.kind.tool
        let targets = reachable.filter { $0.kind.tool == tool }
        swing(toward: nearest.node.position, with: tool) { [weak self] in
            guard let self = self else { return }
            for resource in targets where resource.health > 0 { self.hit(resource) }
        }
    }

    private func distance(to point: CGPoint) -> CGFloat {
        hypot(point.x - hero.position.x, point.y - hero.position.y)
    }

    private func reach(to resource: Resource) -> CGFloat {
        hypot(resource.node.position.x - hero.position.x, (resource.node.position.y - hero.position.y) * 1.3)
    }

    /// Turns the hero toward the target, in any of eight directions, and plays the swing of the right
    /// tool (pickaxe for rocks, axe for plants, sword for slimes); the blow lands where the hero faces.
    private func swing(toward point: CGPoint, with tool: Tool, impact: @escaping () -> Void) {
        actionCooldown = 0.36
        let aim = CGVector(dx: point.x - hero.position.x, dy: point.y - hero.position.y)
        if hypot(aim.dx, aim.dy) > 0.5 { facing = GameScene.direction(of: aim) }
        let level = min(max(state.level(of: tool), 1), Tool.maxLevel)
        attackColumn = (tool.index * Tool.maxLevel + level - 1) * 3
        attackClock = 0
        SoundBank.shared.play(.swing, volume: 0.6)
        if tool == .sword {
            run(.sequence([.wait(forDuration: 0.06), .run { [weak self] in self?.slash() }]))
        }
        run(.sequence([.wait(forDuration: 0.11), .run(impact)]))
    }

    /// A bright crescent beam that sweeps in front of the hero when the sword strikes.
    private func slash() {
        let frames = slashFrames[facing]
        guard !frames.isEmpty else { return }
        let node = SKSpriteNode(texture: frames[0])
        node.size = CGSize(width: 80, height: 80)
        node.position = CGPoint(x: hero.position.x, y: hero.position.y + 16)
        node.zPosition = hero.zPosition + 0.5
        node.blendMode = .add
        world.addChild(node)
        node.run(.sequence([
            .animate(with: frames, timePerFrame: 0.045),
            .fadeOut(withDuration: 0.1),
            .removeFromParent(),
        ]))
    }

    /// A small bar over whatever was hit, showing how much is left; it fades when left alone.
    private func showHealthBar(on node: SKNode, height: CGFloat, fraction: CGFloat) {
        let width: CGFloat = 18
        let bar: SKNode
        if let existing = node.childNode(withName: "health") {
            bar = existing
        } else {
            bar = SKNode()
            bar.name = "health"
            bar.zPosition = 50
            let back = SKSpriteNode(color: UIColor(red: 0.2, green: 0.12, blue: 0.25, alpha: 0.85), size: CGSize(width: width + 2, height: 4))
            back.anchorPoint = CGPoint(x: 0, y: 0.5)
            back.position = CGPoint(x: -width / 2 - 1, y: 0)
            bar.addChild(back)
            let fill = SKSpriteNode(color: .green, size: CGSize(width: width, height: 2))
            fill.name = "fill"
            fill.anchorPoint = CGPoint(x: 0, y: 0.5)
            fill.position = CGPoint(x: -width / 2, y: 0)
            bar.addChild(fill)
            node.addChild(bar)
        }
        bar.position = CGPoint(x: 0, y: height + 5)
        bar.removeAllActions()
        bar.alpha = 1
        if let fill = bar.childNode(withName: "fill") as? SKSpriteNode {
            let f = max(0, min(1, fraction))
            fill.size = CGSize(width: max(1, (width * f).rounded()), height: 2)
            fill.color = f > 0.6 ? UIColor(red: 0.45, green: 0.86, blue: 0.4, alpha: 1)
                : (f > 0.3 ? UIColor(red: 1, green: 0.8, blue: 0.3, alpha: 1) : UIColor(red: 1, green: 0.38, blue: 0.38, alpha: 1))
        }
        bar.run(.sequence([.wait(forDuration: 1.6), .fadeOut(withDuration: 0.3)]))
    }

    private func hit(_ resource: Resource) {
        // Each forge upgrade makes the tool hit harder.
        resource.health -= state.level(of: resource.kind.tool)
        let node = resource.node
        SoundBank.shared.play(resource.kind.tool == .pickaxe ? .mine : .chop)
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
        showHealthBar(on: node, height: node.size.height - 2, fraction: CGFloat(resource.health) / CGFloat(resource.kind.health))
        guard resource.health <= 0 else { return }

        SoundBank.shared.play(.shatter, volume: 0.8)
        burst(at: top, color: resource.kind.particleColor, count: 10)
        resources.removeAll { $0 === resource }
        node.run(.sequence([.group([.scale(to: 0.2, duration: 0.14), .fadeOut(withDuration: 0.14)]), .removeFromParent()]))
        spawnDrops(resource.kind.drops, at: node.position)
    }

    private func hit(_ slime: Slime) {
        slime.health -= CGFloat(state.level(of: .sword))
        SoundBank.shared.play(.squish)
        tapHaptic.impactOccurred(intensity: 0.7)
        let dx = slime.node.position.x - hero.position.x
        let dy = slime.node.position.y - hero.position.y
        let length = max(1, hypot(dx, dy))
        slime.knockback = CGVector(dx: dx / length * 120, dy: dy / length * 120)
        slime.body.color = .red
        slime.body.colorBlendFactor = 0.7
        slime.body.run(.sequence([.wait(forDuration: 0.12), .colorize(withColorBlendFactor: 0, duration: 0.1)]))
        burst(at: CGPoint(x: slime.node.position.x, y: slime.node.position.y + 6), color: slime.color, count: 4)
        showHealthBar(on: slime.node, height: 16, fraction: slime.health / slime.maxHealth)
        guard slime.health <= 0 else { return }

        SoundBank.shared.play(.poof)
        burst(at: CGPoint(x: slime.node.position.x, y: slime.node.position.y + 6), color: slime.color, count: 14)
        slimes.removeAll { $0 === slime }
        slime.node.run(.sequence([.group([.scaleX(to: 1.6, duration: 0.12), .scaleY(to: 0.3, duration: 0.12), .fadeOut(withDuration: 0.12)]), .removeFromParent()]))
        // Tougher slimes leave more goo; coins only come from the merchant.
        let goo = 1 + slime.tier / 2
        spawnDrops([Drop(item: .goo, amount: goo...goo + 1, chance: 1)], at: slime.node.position)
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

    // MARK: - Populating land

    private func populate(tile: Int, animated: Bool) {
        for i in 0..<World.resourceCap {
            if animated {
                run(.sequence([.wait(forDuration: 0.3 + Double(i) * 0.04), .run { [weak self] in self?.spawnResource(on: tile, animated: true) }]))
            } else {
                spawnResource(on: tile, animated: false)
            }
        }
        for _ in 0..<World.tiles[tile].slimeCount { spawnSlime(on: tile) }
    }

    /// A random spot on the tile's land with at least `room` of ground around it, away from water.
    private func randomPoint(on tile: Int, room: CGFloat) -> CGPoint? {
        let c = World.center(of: tile)
        for _ in 0..<40 {
            let p = CGPoint(x: c.x + .random(in: -World.apothem...World.apothem), y: c.y + .random(in: -World.radius...World.radius))
            if World.isInside(p, tile: tile, inset: 4), hasRoom(p, room) { return p }
        }
        return nil
    }

    private func hasRoom(_ p: CGPoint, _ room: CGFloat) -> Bool {
        isLand(p) && isLand(CGPoint(x: p.x + room, y: p.y)) && isLand(CGPoint(x: p.x - room, y: p.y))
            && isLand(CGPoint(x: p.x, y: p.y + room)) && isLand(CGPoint(x: p.x, y: p.y - room))
    }

    private func isClear(_ p: CGPoint, spacing: CGFloat) -> Bool {
        resources.allSatisfy { hypot($0.node.position.x - p.x, $0.node.position.y - p.y) > spacing }
            && hypot(hero.position.x - p.x, hero.position.y - p.y) > 28
            && landmarks.allSatisfy { hypot($0.point.x - p.x, $0.point.y - p.y) > $0.clearance }
            && hypot(spawnPoint.x - p.x, spawnPoint.y - p.y) > 30
    }

    /// Grows one resource, or a little group of the same kind: a copse of trees or a pile of rocks.
    private func spawnResource(on tile: Int, animated: Bool) {
        let count = resources.filter({ $0.tile == tile }).count
        guard count < World.resourceCap else { return }
        var spot: CGPoint?
        for _ in 0..<30 {
            if let p = randomPoint(on: tile, room: 10), isClear(p, spacing: 26) { spot = p; break }
        }
        guard let position = spot else { return }

        // The ground under the spot decides what grows there, so borders mix both biomes.
        let ground = biome(at: position)
        let table = ground.resources
        let total = table.reduce(0) { $0 + $1.weight } + ground.oreWeight
        var roll = Int.random(in: 0..<total)
        var kind = table[0].kind
        var picked = false
        for entry in table {
            if roll < entry.weight { kind = entry.kind; picked = true; break }
            roll -= entry.weight
        }
        if !picked { kind = oreVein(at: position, on: ground) ?? kind }

        var spots = [position]
        let groups = kind.radius >= 5 && Int.random(in: 0..<10) < 6
        if groups {
            let extra = Int.random(in: 1...3)
            for _ in 0..<(extra * 4) where spots.count <= extra && count + spots.count < World.resourceCap {
                let angle = CGFloat.random(in: 0...(2 * .pi))
                let gap = CGFloat.random(in: 14...20)
                let p = CGPoint(x: position.x + cos(angle) * gap, y: position.y + sin(angle) * gap * 0.75)
                let apart = spots.allSatisfy { hypot($0.x - p.x, $0.y - p.y) > 12 }
                if apart, World.isInside(p, tile: tile, inset: 4), hasRoom(p, 8), isClear(p, spacing: 12) { spots.append(p) }
            }
        }
        for (index, p) in spots.enumerated() {
            // Small rocks gather around a big one, and the other way around.
            var member = kind
            if index > 0, let partner = kind.rockPartner, Bool.random() { member = partner }
            addResource(member, on: tile, at: p, animated: animated)
        }
    }

    /// Picks which ore a vein holds: rarer ores need the right biome and more distance from home.
    private func oreVein(at point: CGPoint, on ground: Biome) -> ResourceKind? {
        let distance = World.distanceFromHome(point)
        let weights = Ore.allCases.map { ($0, $0.weight(on: ground, distance: distance)) }
        let total = weights.reduce(0) { $0 + $1.1 }
        guard total > 0 else { return nil }
        var roll = Double.random(in: 0..<total)
        for (ore, weight) in weights {
            if roll < weight { return .ore(ore) }
            roll -= weight
        }
        return .ore(.coal)
    }

    private func addResource(_ kind: ResourceKind, on tile: Int, at position: CGPoint, animated: Bool) {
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
        resources.append(Resource(kind: kind, tile: tile, node: node))
        if animated {
            node.setScale(0)
            node.run(.sequence([.scale(to: 1.15, duration: 0.12), .scale(to: 1, duration: 0.08)]))
        }
    }

    private func spawnSlime(on tile: Int) {
        var found: CGPoint?
        for _ in 0..<20 {
            guard let p = randomPoint(on: tile, room: 14) else { continue }
            if hypot(p.x - hero.position.x, p.y - hero.position.y) > 90, hypot(p.x - campfirePosition.x, p.y - campfirePosition.y) > 110 {
                found = p
                break
            }
        }
        guard let position = found else { return }
        let slime = Slime(tile: tile, tier: World.tiles[tile].tier, biome: biome(at: position))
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
        for tile in unlocked where !isRebuildingLand {
            regrowTimers[tile, default: 0] += dt
            if regrowTimers[tile, default: 0] > 1.6 {
                regrowTimers[tile] = 0
                spawnResource(on: tile, animated: true)
            }
            if slimes.filter({ $0.tile == tile }).count < World.tiles[tile].slimeCount {
                slimeTimers[tile, default: 0] += dt
                if slimeTimers[tile, default: 0] > 8 {
                    slimeTimers[tile] = 0
                    spawnSlime(on: tile)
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
            let nearFire = landmarks.contains { hypot(next.x - $0.point.x, next.y - $0.point.y) < $0.clearance - 4 }
            if World.isInside(next, tile: slime.tile, inset: 12), hasRoom(next, 6), !nearFire { slime.node.position = next }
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
                self.hero.position = self.spawnPoint
                self.cameraNode.position = self.hero.position
                self.state.hearts = self.state.maxHearts
                self.invulnerable = 1.5
                self.isDown = false
                self.state.isDown = false
            },
            .group([.scaleY(to: 1, duration: 0.25), .fadeIn(withDuration: 0.25)]),
        ]))
    }

    // MARK: - Unlocking land

    private func updateOffer() {
        var offer: UnlockOffer?
        if !isDown {
            var best: CGFloat = 36
            for tile in unlocked {
                for neighbor in World.neighbors(of: tile) where !unlocked.contains(neighbor) {
                    let d = World.distance(from: hero.position, toEdgeBetween: tile, and: neighbor)
                    if d < best {
                        best = d
                        let land = World.tiles[neighbor]
                        offer = UnlockOffer(tile: neighbor, name: land.name, price: land.price)
                    }
                }
            }
        }
        if state.offer != offer { state.offer = offer }

        var station: Station?
        if !isDown {
            let shopFront = CGPoint(x: shopPosition.x, y: shopPosition.y - 14)
            let forgeFront = CGPoint(x: forgePosition.x, y: forgePosition.y - 12)
            if hypot(hero.position.x - shopFront.x, hero.position.y - shopFront.y) < 34 { station = .shop }
            if hypot(hero.position.x - forgeFront.x, hero.position.y - forgeFront.y) < 34 { station = .forge }
        }
        if state.station != station { state.station = station }
    }

    private func unlock(_ tile: Int) {
        guard !unlocked.contains(tile), state.spendCoins(World.tiles[tile].price) else { return }
        unlocked.insert(tile)
        state.offer = nil
        SoundBank.shared.play(.unlock, pitchJitter: 0)
        hurtHaptic.impactOccurred()

        // The new land rises out of the sea and joins the rest, with a fresh rounded coast.
        // Building it takes a moment, so it happens off the main thread.
        let renderer = landRenderer
        let tiles = unlocked
        isRebuildingLand = true
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let result = renderer.render(unlocked: tiles)
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.isRebuildingLand = false
                if let result = result { self.apply(result, animated: true) }
                self.populate(tile: tile, animated: true)
            }
        }
        if let ghost = ghosts.removeValue(forKey: tile) {
            ghost.run(.sequence([.fadeOut(withDuration: 0.5), .removeFromParent()]))
        }
        if let lock = lockSigns.removeValue(forKey: tile) {
            lock.removeAllActions()
            lock.run(.sequence([.group([.scale(to: 2, duration: 0.25), .fadeOut(withDuration: 0.25)]), .removeFromParent()]))
        }
        refreshLocks()
        state.unlockedTiles = unlocked
        state.onSave?()
        let c = World.center(of: tile)
        let colors: [UIColor] = [.white, .yellow, .systemPink, .cyan, .orange]
        for i in 0..<10 {
            run(.sequence([.wait(forDuration: Double(i) * 0.08), .run { [weak self] in
                guard let self = self else { return }
                let p = CGPoint(x: (self.hero.position.x + c.x) / 2 + .random(in: -90...90), y: (self.hero.position.y + c.y) / 2 + .random(in: -70...70))
                self.burst(at: p, color: colors[i % colors.count], count: 12)
            }]))
        }
    }

    /// A lock floats just past the edge of every tile for sale next to the land the player owns.
    private func refreshLocks() {
        for tile in 0..<World.tileCount where !unlocked.contains(tile) {
            let owned = World.neighbors(of: tile).filter { unlocked.contains($0) }
            guard let from = owned.min(by: { hypot(World.center(of: $0).x, World.center(of: $0).y) < hypot(World.center(of: $1).x, World.center(of: $1).y) }) else {
                continue
            }
            let p = World.center(of: from)
            let q = World.center(of: tile)
            let length = hypot(q.x - p.x, q.y - p.y)
            let spot = CGPoint(x: (p.x + q.x) / 2 + (q.x - p.x) / length * 26, y: (p.y + q.y) / 2 + (q.y - p.y) / length * 26)
            if let lock = lockSigns[tile] {
                lock.position = spot
                continue
            }
            let lock = SKSpriteNode(texture: Art.texture("ui_lock"))
            lock.position = spot
            lock.zPosition = 4
            lock.run(.repeatForever(.sequence([
                .moveBy(x: 0, y: 4, duration: 0.8),
                .moveBy(x: 0, y: -4, duration: 0.8),
            ])))
            world.addChild(lock)
            lockSigns[tile] = lock
        }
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
