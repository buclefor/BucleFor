import SpriteKit
import UIKit

final class Zombie {
    let node = SKNode()
    let body = SKSpriteNode()
    let sheet: Int
    var health = 3
    let speed = CGFloat.random(in: 18...30)
    var velocity = CGVector.zero
    var direction = Int.random(in: 0..<8)
    var stridePhase = CGFloat.random(in: 0...8)
    var wanderHeading = CGFloat.random(in: 0...(2 * .pi))
    var wanderTimer = CGFloat.random(in: 1...4)
    var attackCooldown: CGFloat = 0
    var isDead = false

    init(position: CGPoint, sheet: Int) {
        self.sheet = sheet
        node.position = position
        let shadow = SKSpriteNode(texture: Effects.shadow)
        shadow.position = CGPoint(x: 0, y: 1)
        node.addChild(shadow)
        body.anchorPoint = CGPoint(x: 0.5, y: 10 / SpriteSheet.frameSize)
        body.size = CGSize(width: SpriteSheet.frameSize, height: SpriteSheet.frameSize)
        node.addChild(body)
    }
}

private struct Bullet {
    let node: SKSpriteNode
    let velocity: CGVector
    var life: CGFloat
}

final class GameScene: SKScene {
    private enum HeroFrames {
        static let walk = 0, walkAiming = 8, idle = 16, idleAiming = 17
    }

    private enum ZombieFrames {
        static let walk = 0, death = 8, deathCount = 6
    }

    private let maxSpeed: CGFloat = 88
    private let strideLength: CGFloat = 56  // distance covered by one full walk cycle
    private let zombiePopulation = 14

    let state: GameState
    private let map = CityMap()
    private let world = SKNode()
    private let cameraNode = SKCameraNode()
    private var canopies: [SKSpriteNode] = []
    private var canopyAlpha: CGFloat = 1

    private let heroSheet = SpriteSheet(name: "hero")
    private let zombieSheets = (0..<3).map { SpriteSheet(name: "zombie_\($0)") }
    private let hero = SKNode()
    private let heroBody = SKSpriteNode()
    private var heroVelocity = CGVector.zero
    private var heroDirection = 0
    private var heroStride: CGFloat = 0
    private var health: CGFloat = 100
    private var hurtCooldown: CGFloat = 0
    private var aimTime: CGFloat = 0
    private var fireCooldown: CGFloat = 0
    private var isDead = false

    private var zombies: [Zombie] = []
    private var bullets: [Bullet] = []
    private var decals: [SKNode] = []
    private var flowField: [Int32] = []
    private var flowTimer: CGFloat = 0
    private var respawnTimers: [CGFloat] = []

    private var moveInput = CGVector.zero
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickRing = SKShapeNode(circleOfRadius: 44)
    private let joystickKnob = SKShapeNode(circleOfRadius: 16)
    private let vignette = SKSpriteNode(texture: Effects.vignette)
    private let damageFlash = SKSpriteNode(color: .red, size: CGSize(width: 10, height: 10))

    private var shakeTime: CGFloat = 0
    private var publishTimer: CGFloat = 0
    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let haptics = UIImpactFeedbackGenerator(style: .light)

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
        backgroundColor = UIColor(red: 0.42, green: 0.41, blue: 0.4, alpha: 1)
        addChild(world)
        addChild(cameraNode)
        camera = cameraNode
        canopies = map.addLayers(to: world, groundZ: 0, canopyZ: 500)

        hero.position = map.spawnPoint
        let shadow = SKSpriteNode(texture: Effects.shadow)
        shadow.position = CGPoint(x: 0, y: 1)
        hero.addChild(shadow)
        heroBody.anchorPoint = CGPoint(x: 0.5, y: 10 / SpriteSheet.frameSize)
        heroBody.size = CGSize(width: SpriteSheet.frameSize, height: SpriteSheet.frameSize)
        hero.addChild(heroBody)
        world.addChild(hero)

        vignette.zPosition = 900
        cameraNode.addChild(vignette)
        damageFlash.alpha = 0
        damageFlash.zPosition = 901
        cameraNode.addChild(damageFlash)
        for node in [joystickRing, joystickKnob] {
            node.zPosition = 950
            node.alpha = 0
            cameraNode.addChild(node)
        }
        joystickRing.strokeColor = UIColor(white: 1, alpha: 0.3)
        joystickRing.lineWidth = 1.5
        joystickRing.fillColor = UIColor(white: 1, alpha: 0.04)
        joystickKnob.strokeColor = .clear
        joystickKnob.fillColor = UIColor(white: 1, alpha: 0.4)

        for _ in 0..<zombiePopulation { spawnZombie(minimumDistance: 420) }
        layout()
        cameraNode.position = hero.position
        updateHeroSprite()
    }

    override func didChangeSize(_ oldSize: CGSize) {
        guard isSetUp else { return }
        layout()
    }

    private func layout() {
        // Whole device pixels per art pixel keep the pixel art crisp; about 400 art pixels fit vertically.
        let screenScale = view?.contentScaleFactor ?? UIScreen.main.scale
        let pixelsPerArtPixel = max(1, (min(size.width, size.height) * screenScale / 400).rounded())
        cameraNode.setScale(screenScale / pixelsPerArtPixel)
        vignette.size = CGSize(width: size.width * 1.15, height: size.height * 1.15)
        damageFlash.size = size
    }

    // MARK: - Loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        if !isDead {
            updateHero(dt)
            autoShoot(dt)
        }
        updateZombies(dt)
        updateRespawns(dt)
        updateBullets(dt)
        updateCanopies(dt)
        updateCamera(dt)

        publishTimer += dt
        if publishTimer > 0.1 {
            publishTimer = 0
            if state.health != health / 100 { state.health = health / 100 }
        }
    }

    private func depth(_ y: CGFloat) -> CGFloat { 100 + (map.height - y) / 10_000 }

    private func updateHero(_ dt: CGFloat) {
        hurtCooldown = max(0, hurtCooldown - dt)
        aimTime = max(0, aimTime - dt)
        // Ease toward the joystick velocity so starts, stops and turns feel smooth.
        let target = CGVector(dx: moveInput.dx * maxSpeed, dy: moveInput.dy * maxSpeed)
        let response = min(1, dt * (hypot(target.dx, target.dy) > 1 ? 9 : 12))
        heroVelocity.dx += (target.dx - heroVelocity.dx) * response
        heroVelocity.dy += (target.dy - heroVelocity.dy) * response
        let before = hero.position
        move(hero, by: CGVector(dx: heroVelocity.dx * dt, dy: heroVelocity.dy * dt), radius: 7)
        let travelled = hypot(hero.position.x - before.x, hero.position.y - before.y)
        heroStride = (heroStride + travelled / strideLength * 8).truncatingRemainder(dividingBy: 8)
        if aimTime == 0 && hypot(heroVelocity.dx, heroVelocity.dy) > 12 {
            heroDirection = SpriteSheet.direction(for: heroVelocity)
        }
        updateHeroSprite(isMoving: travelled / max(dt, 0.001) > 8)
        hero.zPosition = depth(hero.position.y)
    }

    private func updateHeroSprite(isMoving: Bool = false) {
        let aiming = aimTime > 0
        let column: Int
        if isMoving {
            column = (aiming ? HeroFrames.walkAiming : HeroFrames.walk) + Int(heroStride) % 8
        } else {
            column = aiming ? HeroFrames.idleAiming : HeroFrames.idle
        }
        heroBody.texture = heroSheet.frame(direction: heroDirection, column: column)
    }

    private func move(_ node: SKNode, by delta: CGVector, radius: CGFloat) {
        var position = node.position
        let stepX = CGPoint(x: position.x + delta.dx, y: position.y)
        if !map.isBlocked(stepX, radius: radius) { position = stepX }
        let stepY = CGPoint(x: position.x, y: position.y + delta.dy)
        if !map.isBlocked(stepY, radius: radius) { position = stepY }
        node.position = position
    }

    private func updateCanopies(_ dt: CGFloat) {
        // Tree tops turn see-through while the hero walks underneath them.
        let target: CGFloat = map.isUnderCanopy(CGPoint(x: hero.position.x, y: hero.position.y + 30)) ? 0.5 : 1
        canopyAlpha += (target - canopyAlpha) * min(1, dt * 8)
        for canopy in canopies { canopy.alpha = canopyAlpha }
    }

    private func updateCamera(_ dt: CGFloat) {
        let viewWidth = size.width * cameraNode.xScale, viewHeight = size.height * cameraNode.yScale
        var target = CGPoint(x: hero.position.x + heroVelocity.dx * 0.35, y: hero.position.y + 30 + heroVelocity.dy * 0.35)
        target.x = min(max(target.x, viewWidth / 2), map.width - viewWidth / 2)
        target.y = min(max(target.y, viewHeight / 2), map.height - viewHeight / 2)
        let blend = min(1, dt * 4)
        var position = CGPoint(x: cameraNode.position.x + (target.x - cameraNode.position.x) * blend,
                               y: cameraNode.position.y + (target.y - cameraNode.position.y) * blend)
        if shakeTime > 0 {
            shakeTime -= dt
            position.x += CGFloat.random(in: -1.5...1.5)
            position.y += CGFloat.random(in: -1.5...1.5)
        }
        cameraNode.position = position
    }

    // MARK: - Zombies

    private func spawnZombie(minimumDistance: CGFloat) {
        guard let point = map.randomStreetPoint(awayFrom: hero.position, minimum: minimumDistance) else { return }
        let zombie = Zombie(position: point, sheet: Int.random(in: 0..<zombieSheets.count))
        zombie.node.alpha = 0
        zombie.node.run(.fadeIn(withDuration: 1))
        world.addChild(zombie.node)
        zombies.append(zombie)
    }

    /// Fallen zombies are replaced by new ones far from the hero, so the streets never empty out.
    private func updateRespawns(_ dt: CGFloat) {
        respawnTimers = respawnTimers.map { $0 - dt }
        while let first = respawnTimers.first, first <= 0 {
            respawnTimers.removeFirst()
            spawnZombie(minimumDistance: 520)
        }
    }

    private func updateZombies(_ dt: CGFloat) {
        flowTimer -= dt
        if flowTimer <= 0 {
            flowTimer = 0.4
            flowField = map.flowField(toward: hero.position)
        }
        for zombie in zombies where !zombie.isDead {
            let position = zombie.node.position
            let toHero = CGVector(dx: hero.position.x - position.x, dy: hero.position.y - position.y)
            let distance = hypot(toHero.dx, toHero.dy)
            let isChasing = !isDead && (distance < 140 || (distance < 320 && map.hasLineOfSight(from: position, to: hero.position)))

            var desired: CGVector
            var speed = zombie.speed
            if isChasing {
                desired = chaseDirection(from: position, toHero: toHero, distance: distance)
                speed *= distance < 60 ? 1.25 : 1.1
            } else {
                zombie.wanderTimer -= dt
                if zombie.wanderTimer <= 0 {
                    zombie.wanderTimer = CGFloat.random(in: 2...5)
                    zombie.wanderHeading += CGFloat.random(in: -1.5...1.5)
                }
                desired = CGVector(dx: cos(zombie.wanderHeading), dy: sin(zombie.wanderHeading))
                speed *= 0.45
            }
            for other in zombies where other !== zombie && !other.isDead {
                let dx = position.x - other.node.position.x, dy = position.y - other.node.position.y
                let gap = hypot(dx, dy)
                if gap > 0.01 && gap < 22 {
                    desired.dx += dx / gap * 0.8
                    desired.dy += dy / gap * 0.8
                }
            }
            let length = max(hypot(desired.dx, desired.dy), 0.001)
            let target = CGVector(dx: desired.dx / length * speed, dy: desired.dy / length * speed)
            zombie.velocity.dx += (target.dx - zombie.velocity.dx) * min(1, dt * 4)
            zombie.velocity.dy += (target.dy - zombie.velocity.dy) * min(1, dt * 4)
            move(zombie.node, by: CGVector(dx: zombie.velocity.dx * dt, dy: zombie.velocity.dy * dt), radius: 7)
            let travelled = hypot(zombie.node.position.x - position.x, zombie.node.position.y - position.y)
            if !isChasing && travelled < 0.05 * speed * dt { zombie.wanderHeading += .pi * 0.75 }  // bumped into something
            zombie.stridePhase = (zombie.stridePhase + travelled / 40 * 8).truncatingRemainder(dividingBy: 8)
            if hypot(zombie.velocity.dx, zombie.velocity.dy) > 3 {
                zombie.direction = SpriteSheet.direction(for: isChasing && distance < 80 ? toHero : zombie.velocity)
            }
            zombie.body.texture = zombieSheets[zombie.sheet].frame(direction: zombie.direction, column: ZombieFrames.walk + Int(zombie.stridePhase) % 8)
            zombie.node.zPosition = depth(zombie.node.position.y)

            zombie.attackCooldown = max(0, zombie.attackCooldown - dt)
            if !isDead && distance < 18 && zombie.attackCooldown == 0 && hurtCooldown == 0 {
                zombie.attackCooldown = 1
                hurtHero(from: position)
            }
        }
    }

    private func chaseDirection(from position: CGPoint, toHero: CGVector, distance: CGFloat) -> CGVector {
        if distance < 90 && map.hasLineOfSight(from: position, to: hero.position) { return toHero }
        guard flowField.count == map.columns * map.rows else { return toHero }
        let here = map.cell(at: position)
        var best: (column: Int, row: Int)?
        var bestValue = Int32.max
        for dr in -1...1 {
            for dc in -1...1 where dc != 0 || dr != 0 {
                let c = here.column + dc, r = here.row + dr
                guard c >= 0, r >= 0, c < map.columns, r < map.rows else { continue }
                if dc != 0 && dr != 0 && (map.isBlocked(column: here.column + dc, row: here.row) || map.isBlocked(column: here.column, row: here.row + dr)) { continue }
                let value = flowField[r * map.columns + c]
                if value >= 0 && value < bestValue {
                    bestValue = value
                    best = (c, r)
                }
            }
        }
        guard let next = best else { return toHero }
        let point = map.center(column: next.column, row: next.row)
        return CGVector(dx: point.x - position.x, dy: point.y - position.y)
    }

    private func hurtHero(from source: CGPoint) {
        health = max(0, health - 12)
        hurtCooldown = 0.4
        let away = CGVector(dx: hero.position.x - source.x, dy: hero.position.y - source.y)
        let length = max(hypot(away.dx, away.dy), 0.001)
        heroVelocity = CGVector(dx: away.dx / length * 140, dy: away.dy / length * 140)
        heroBody.run(.sequence([.colorize(with: .red, colorBlendFactor: 0.6, duration: 0), .wait(forDuration: 0.12), .colorize(withColorBlendFactor: 0, duration: 0.12)]))
        damageFlash.removeAllActions()
        damageFlash.alpha = 0.2
        damageFlash.run(.fadeOut(withDuration: 0.4))
        shakeTime = 0.2
        UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
        world.addChild(Effects.burst(at: CGPoint(x: hero.position.x, y: hero.position.y + 40), colors: [UIColor(red: 0.6, green: 0.05, blue: 0.05, alpha: 1)], count: 12, speed: 45, z: 300))
        if health <= 0 { heroDied() }
    }

    private func heroDied() {
        isDead = true
        state.isDead = true
        moveInput = .zero
        heroVelocity = .zero
        joystickTouch = nil
        heroBody.run(.fadeAlpha(to: 0.3, duration: 0.6))
        addDecal(at: hero.position, scale: 1.8)
        UINotificationFeedbackGenerator().notificationOccurred(.error)
        run(.wait(forDuration: 2.5)) { [weak self] in self?.respawnHero() }
    }

    private func respawnHero() {
        hero.position = map.spawnPoint
        cameraNode.position = hero.position
        health = 100
        isDead = false
        state.isDead = false
        heroBody.removeAllActions()
        heroBody.alpha = 1
        heroBody.colorBlendFactor = 0
        for zombie in zombies where !zombie.isDead && hypot(zombie.node.position.x - hero.position.x, zombie.node.position.y - hero.position.y) < 400 {
            zombie.node.removeFromParent()
            respawnTimers.append(2)
        }
        zombies.removeAll { $0.node.parent == nil }
    }

    // MARK: - Shooting

    /// Fires automatically at the closest zombie in sight; the pistol never runs out.
    private func autoShoot(_ dt: CGFloat) {
        fireCooldown = max(0, fireCooldown - dt)
        guard fireCooldown == 0 else { return }
        let eye = CGPoint(x: hero.position.x, y: hero.position.y + 8)
        var target: Zombie?
        var bestDistance: CGFloat = 230
        for zombie in zombies where !zombie.isDead {
            let d = hypot(zombie.node.position.x - hero.position.x, zombie.node.position.y - hero.position.y)
            if d < bestDistance && map.hasLineOfSight(from: eye, to: CGPoint(x: zombie.node.position.x, y: zombie.node.position.y + 8)) {
                bestDistance = d
                target = zombie
            }
        }
        guard let zombie = target else { return }
        fireCooldown = 0.32
        aimTime = 0.5
        let toTarget = CGVector(dx: zombie.node.position.x - hero.position.x, dy: zombie.node.position.y - hero.position.y)
        heroDirection = SpriteSheet.direction(for: toTarget)
        updateHeroSprite(isMoving: hypot(heroVelocity.dx, heroVelocity.dy) > 8)

        let muzzle = muzzlePoint()
        let aimPoint = CGPoint(x: zombie.node.position.x, y: zombie.node.position.y + 34)
        let dx = aimPoint.x - muzzle.x, dy = aimPoint.y - muzzle.y
        let length = max(hypot(dx, dy), 0.001)
        let spread = CGFloat.random(in: -0.03...0.03)
        let velocity = CGVector(dx: (dx * cos(spread) - dy * sin(spread)) / length * 700,
                                dy: (dx * sin(spread) + dy * cos(spread)) / length * 700)

        let tracer = SKSpriteNode(color: UIColor(red: 1, green: 0.93, blue: 0.62, alpha: 1), size: CGSize(width: 10, height: 1.5))
        tracer.position = muzzle
        tracer.zRotation = atan2(velocity.dy, velocity.dx)
        tracer.zPosition = 400
        tracer.blendMode = .add
        world.addChild(tracer)
        bullets.append(Bullet(node: tracer, velocity: velocity, life: 0.6))

        let flash = SKSpriteNode(texture: Effects.muzzleFlash)
        flash.position = muzzle
        flash.zPosition = 401
        flash.blendMode = .add
        flash.setScale(1.4)
        flash.zRotation = CGFloat.random(in: 0...(.pi))
        world.addChild(flash)
        flash.run(.sequence([.wait(forDuration: 0.045), .removeFromParent()]))
        let glow = SKSpriteNode(texture: Effects.glow)
        glow.position = muzzle
        glow.zPosition = 399
        glow.blendMode = .add
        glow.setScale(2.4)
        world.addChild(glow)
        glow.run(.sequence([.fadeOut(withDuration: 0.12), .removeFromParent()]))

        let casing = SKSpriteNode(color: UIColor(red: 0.9, green: 0.72, blue: 0.3, alpha: 1), size: CGSize(width: 2, height: 1))
        casing.position = CGPoint(x: hero.position.x, y: hero.position.y + 40)
        casing.zPosition = hero.zPosition + 0.001
        world.addChild(casing)
        let side: CGFloat = toTarget.dx >= 0 ? -1 : 1
        casing.run(.sequence([
            .group([.moveBy(x: side * CGFloat.random(in: 8...14), y: -36, duration: 0.35), .rotate(byAngle: 8, duration: 0.35)]),
            .wait(forDuration: 2), .fadeOut(withDuration: 0.5), .removeFromParent()
        ]))
        shakeTime = max(shakeTime, 0.04)
        haptics.impactOccurred(intensity: 0.4)
    }

    /// Where the pistol barrel is for each of the eight aiming directions.
    private func muzzlePoint() -> CGPoint {
        let angle = CGFloat(heroDirection) * .pi / 4
        let screen = CGVector(dx: sin(angle), dy: -cos(angle))
        return CGPoint(x: hero.position.x + screen.dx * 30, y: hero.position.y + 44 + screen.dy * 16)
    }

    private func updateBullets(_ dt: CGFloat) {
        var remaining: [Bullet] = []
        for var bullet in bullets {
            bullet.life -= dt
            let start = bullet.node.position
            var hit = false
            // Sub-steps so fast bullets never skip over a zombie or a thin wall.
            for step in 1...5 {
                let t = CGFloat(step) / 5
                let point = CGPoint(x: start.x + bullet.velocity.dx * dt * t, y: start.y + bullet.velocity.dy * dt * t)
                if let zombie = zombies.first(where: { !$0.isDead && abs($0.node.position.x - point.x) < 11 && point.y - $0.node.position.y > 4 && point.y - $0.node.position.y < 62 }) {
                    damage(zombie, direction: bullet.velocity, at: point)
                    hit = true
                    break
                }
                if map.isBlocked(CGPoint(x: point.x, y: point.y - 34)) {
                    world.addChild(Effects.burst(at: point, colors: [.white, UIColor(white: 0.6, alpha: 1)], count: 6, speed: 50, z: 450))
                    hit = true
                    break
                }
                bullet.node.position = point
            }
            if hit || bullet.life <= 0 {
                bullet.node.removeFromParent()
            } else {
                remaining.append(bullet)
            }
        }
        bullets = remaining
    }

    private func damage(_ zombie: Zombie, direction: CGVector, at point: CGPoint) {
        zombie.health -= 1
        let length = max(hypot(direction.dx, direction.dy), 0.001)
        zombie.velocity = CGVector(dx: direction.dx / length * 60, dy: direction.dy / length * 60)
        zombie.body.run(.sequence([.colorize(with: UIColor(red: 1, green: 0.35, blue: 0.3, alpha: 1), colorBlendFactor: 0.75, duration: 0),
                                   .wait(forDuration: 0.06), .colorize(withColorBlendFactor: 0, duration: 0.1)]))
        world.addChild(Effects.burst(at: point, colors: [UIColor(red: 0.75, green: 0.08, blue: 0.08, alpha: 1), UIColor(red: 0.35, green: 0.02, blue: 0.02, alpha: 1)],
                                     count: 16, speed: 80, angle: atan2(direction.dy, direction.dx), spread: 1.1, z: 450))
        if Bool.random() { addDecal(at: CGPoint(x: zombie.node.position.x + direction.dx / length * 10, y: zombie.node.position.y + direction.dy / length * 6), scale: 0.8) }
        guard zombie.health <= 0 else { return }

        zombie.isDead = true
        zombie.body.removeAllActions()
        zombie.body.colorBlendFactor = 0
        // Fall away from the shot: face the shooter, then play the falling frames.
        zombie.direction = SpriteSheet.direction(for: CGVector(dx: -direction.dx, dy: -direction.dy))
        let frames = (0..<ZombieFrames.deathCount).map { zombieSheets[zombie.sheet].frame(direction: zombie.direction, column: ZombieFrames.death + $0) }
        zombie.body.run(.sequence([.animate(with: frames, timePerFrame: 0.07), .wait(forDuration: 8), .fadeOut(withDuration: 1.5)]))
        zombie.node.run(.sequence([.wait(forDuration: 0.4), .run { [weak self] in self?.addDecal(at: zombie.node.position, scale: 1.6) }, .wait(forDuration: 9.2), .removeFromParent()]))
        zombie.node.zPosition = 3
        run(.wait(forDuration: 10)) { [weak self] in self?.zombies.removeAll { $0 === zombie } }
        respawnTimers.append(8)
        shakeTime = max(shakeTime, 0.08)
        haptics.impactOccurred(intensity: 0.8)
    }

    private func addDecal(at point: CGPoint, scale: CGFloat) {
        let splat = SKSpriteNode(texture: Effects.bloodSplats.randomElement())
        splat.position = point
        splat.zPosition = 2
        splat.setScale(scale)
        splat.xScale *= Bool.random() ? 1 : -1
        world.addChild(splat)
        decals.append(splat)
        splat.run(.sequence([.wait(forDuration: 40), .fadeOut(withDuration: 3), .removeFromParent()]))
        if decals.count > 80 { decals.removeFirst().removeFromParent() }
    }

    // MARK: - Touch controls

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard !isDead, joystickTouch == nil, let touch = touches.first else { return }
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
        let radius: CGFloat = 44
        if length > radius { offset = CGVector(dx: offset.dx / length * radius, dy: offset.dy / length * radius) }
        joystickKnob.position = CGPoint(x: joystickOrigin.x + offset.dx, y: joystickOrigin.y + offset.dy)
        // Analog: a short drag walks slowly, a full drag walks at full speed.
        moveInput = length < 5 ? .zero : CGVector(dx: offset.dx / radius, dy: offset.dy / radius)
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
