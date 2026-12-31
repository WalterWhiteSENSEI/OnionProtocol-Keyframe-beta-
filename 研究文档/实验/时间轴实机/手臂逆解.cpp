// Two-link IK in shoulder-parent coordinates. All modes accept batches over stdio.
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

namespace {
constexpr double pi = 3.14159265358979323846;

struct Point {
    double x, y;
};

struct Angles {
    double shoulder, elbow;
};

double length(Point point) {
    return std::hypot(point.x, point.y);
}

Point rotate(Point point, double angle) {
    return {point.x * std::cos(angle) - point.y * std::sin(angle),
            point.x * std::sin(angle) + point.y * std::cos(angle)};
}

bool solve(Point upper, Point lower, Point target, Angles& result) {
    const double a = length(upper);
    const double b = length(lower);
    const double radius = length(target);
    if (!(a > 0 && b > 0 && radius > 0)) return false;
    const double cosine = (radius * radius - a * a - b * b) / (2 * a * b);
    if (std::abs(cosine) > 1 + 1e-12) return false;

    // Keep the positive bend branch for this test. Preserve the neutral offsets.
    const double bend = std::acos(std::max(-1.0, std::min(1.0, cosine)));
    const double upperAxis = std::atan2(upper.y, upper.x);
    const double lowerAxis = std::atan2(lower.y, lower.x);
    const double shoulder = std::atan2(target.y, target.x)
        - std::atan2(b * std::sin(bend), a + b * std::cos(bend)) - upperAxis;
    const double elbow = bend + upperAxis - lowerAxis;
    const Point first = rotate(upper, shoulder);
    const Point second = rotate(lower, shoulder + elbow);
    const double error = std::hypot(first.x + second.x - target.x, first.y + second.y - target.y);
    result = {shoulder * 180 / pi, elbow * 180 / pi};
    return error < 1e-9 && std::abs(result.shoulder) <= 30 && std::abs(result.elbow) <= 30;
}
int planar() {
    Point upper, lower;
    if (!(std::cin >> upper.x >> upper.y >> lower.x >> lower.y)) return 1;
    std::cout << std::setprecision(16) << "READY" << std::endl;
    int count;
    while (std::cin >> count) {
        if (count < 2 || count > 4096) return 2;
        std::vector<Angles> keys(count);
        bool valid = true;
        for (auto& angles : keys) {
            Point target;
            if (!(std::cin >> target.x >> target.y)) return 3;
            if (!solve(upper, lower, target, angles)) valid = false;
        }
        if (!valid) {
            std::cout << "UNREACHABLE_OR_OUT_OF_RANGE" << std::endl;
            continue;
        }
        std::cout << count;
        for (auto key : keys) std::cout << ' ' << key.shoulder << ' ' << key.elbow;
        std::cout << std::endl;
    }
    return std::cin.eof() ? 0 : 4;
}

struct Vec3 {
    double x, y, z;
    Vec3 operator+(Vec3 v) const { return {x + v.x, y + v.y, z + v.z}; }
    Vec3 operator-(Vec3 v) const { return {x - v.x, y - v.y, z - v.z}; }
    Vec3 operator*(double factor) const { return {x * factor, y * factor, z * factor}; }
    double dot(Vec3 v) const { return x * v.x + y * v.y + z * v.z; }
    Vec3 cross(Vec3 v) const {
        return {y * v.z - z * v.y, z * v.x - x * v.z, x * v.y - y * v.x};
    }
    double norm() const { return std::sqrt(dot(*this)); }
};

std::istream& operator>>(std::istream& input, Vec3& v) {
    return input >> v.x >> v.y >> v.z;
}

// Input is one measured shoulder, elbow, wrist and requested elbow per row.
// Project in world space without imposing the FK solver's joint limits.
int elbowCheck() {
    std::cout << std::setprecision(17);
    while (std::cin >> std::ws && !std::cin.eof()) {
        Vec3 shoulder, elbow, wrist, requested;
        if (!(std::cin >> shoulder >> elbow >> wrist >> requested)) return 3;
        const Vec3 arm = wrist - shoulder;
        const Vec3 upper = elbow - shoulder;
        const Vec3 delta = requested - shoulder;
        if (!std::isfinite(arm.norm()) || !std::isfinite(upper.norm()) || !std::isfinite(delta.norm()))
            return 4;

        // For coincident endpoints the feasible locus is a sphere.
        Vec3 axis{};
        if (arm.norm() > 1e-12) axis = arm * (1 / arm.norm());
        const Vec3 center = shoulder + axis * upper.dot(axis);
        const double radius = (elbow - center).norm();
        const Vec3 direction = delta - axis * delta.dot(axis);
        const double offset = direction.norm();
        if (radius > 1e-12 && offset <= 1e-12) {
            std::cout << "AMBIGUOUS " << (elbow - requested).norm() << '\n';
            continue;
        }
        const Vec3 nearest = radius <= 1e-12 ? center : center + direction * (radius / offset);
        std::cout << "POINT " << (nearest - requested).norm() << ' '
                  << nearest.x << ' ' << nearest.y << ' ' << nearest.z << '\n';
    }
    return std::cin.eof() ? 0 : 4;
}

struct Rotation {
    Vec3 xyz;
    double w;
    Vec3 apply(Vec3 v) const {
        const Vec3 t = xyz.cross(v) * 2;
        return v + t * w + xyz.cross(t);
    }
    Rotation inverse() const { return {xyz * -1, w}; }
    Rotation operator*(Rotation r) const {
        return {r.xyz * w + xyz * r.w + xyz.cross(r.xyz), w * r.w - xyz.dot(r.xyz)};
    }
};

std::ostream& operator<<(std::ostream& output, Rotation q) {
    return output << q.xyz.x << ' ' << q.xyz.y << ' ' << q.xyz.z << ' ' << q.w;
}

// Both axes and the measured elbow quaternion are local FK data. The normal
// of the bend plane is perpendicular to each bone in its own frame.
double signedBendTwist(Vec3 axis, Vec3 reference, Vec3 normal) {
    return std::atan2(axis.dot(reference.cross(normal)), reference.dot(normal)) * 180 / pi;
}

// One arm per line: L|R, elbow local XYZ, wrist local XYZ, elbow local XYZW.
int bendPredict() {
    std::cout << std::setprecision(17);
    while (std::cin >> std::ws && !std::cin.eof()) {
        std::string side;
        Vec3 upper, lower;
        Rotation elbow;
        if (!(std::cin >> side >> upper >> lower >> elbow.xyz >> elbow.w) || (side != "L" && side != "R"))
            return 3;
        const double a = upper.norm(), b = lower.norm();
        const double q = std::hypot(elbow.xyz.norm(), elbow.w);
        if (!(a > 1e-9 && b > 1e-9 && std::isfinite(a) && std::isfinite(b))) {
            std::cout << "UNKNOWN LENGTH\n";
            continue;
        }
        if (!(std::abs(q - 1) < 1e-4)) {
            std::cout << "UNKNOWN ROTATION\n";
            continue;
        }
        upper = upper * (1 / a);
        lower = lower * (1 / b);
        elbow = {elbow.xyz * (1 / q), elbow.w / q};
        const Vec3 normal = upper.cross(elbow.apply(lower));
        // At rest these rigs have small, measurable offsets between local axes.
        // Their residual cross product alone cannot identify a bend direction.
        if (normal.norm() <= upper.cross(lower).norm() + 1e-7) {
            std::cout << "UNKNOWN PLANE\n";
            continue;
        }
        const Vec3 reference{0, side == "L" ? 1.0 : -1.0, 0};
        if (upper.cross(reference).norm() <= 1e-7 || lower.cross(reference).norm() <= 1e-7) {
            std::cout << "UNKNOWN REFERENCE\n";
            continue;
        }
        const double first = signedBendTwist(upper, reference, normal);
        const double second = signedBendTwist(lower, reference, elbow.inverse().apply(normal));
        std::cout << "TWIST " << first << ' ' << second << ' '
                  << (std::abs(first) > 90) << ' ' << (std::abs(second) > 90) << '\n';
    }
    return std::cin.eof() ? 0 : 4;
}

bool withinLimit(Rotation q) {
    return q.w >= std::cos(pi / 12) - 1e-12;
}

bool readInitial(Rotation& q) {
    if (!(std::cin >> q.xyz >> q.w)) return false;
    const double norm = std::hypot(q.xyz.norm(), q.w);
    if (!(std::abs(norm - 1) < 1e-4)) return false;
    const double scale = std::copysign(1 / norm, q.w);
    q = {q.xyz * scale, q.w * scale};
    return withinLimit(q);
}

// Shortest correction from the sampled joint orientation. Two poses within
// 30 degrees of neutral may differ by up to 60 degrees.
bool swing(Vec3 from, Vec3 to, Rotation& rotation, const Rotation* initial) {
    if (initial) from = initial->apply(from);
    const double scale = from.norm() * to.norm();
    const double minimumCosine = initial ? .5 - 1e-12 : std::cos(pi / 6);
    if (!(scale > 0 && from.dot(to) >= scale * minimumCosine)) return false;
    const Vec3 cross = from.cross(to);
    const double scalar = scale + from.dot(to);
    const double norm = std::hypot(cross.norm(), scalar);
    rotation = {cross * (1 / norm), scalar / norm};
    if (initial) rotation = rotation * *initial;
    return withinLimit(rotation);
}

struct Pose {
    Rotation shoulder, elbow;
};

// Blend the measured bend direction into the requested pole. Using distance
// from the start (rather than sample index) keeps outbound and return poses
// identical at the same target, including batches with uneven key spacing.
struct BendPath {
    Vec3 wrist{}, direction{};
    double reach = 0;

    BendPath(Vec3 upper, Vec3 lower, const Pose* start, const std::vector<Vec3>& targets) {
        if (!start) return;
        const Vec3 elbow = start->shoulder.apply(upper);
        wrist = elbow + start->shoulder.apply(start->elbow.apply(lower));
        if (wrist.norm() < 1e-9) return;
        direction = elbow - wrist * (elbow.dot(wrist) / wrist.dot(wrist));
        for (const auto& target : targets)
            reach = std::max(reach, (target - wrist).norm());
    }
    Vec3 poleAt(Vec3 target, Vec3 pole) const {
        if (reach < 1e-10 || direction.norm() < 1e-9) return pole;
        const double t = (target - wrist).norm() / reach;
        return direction * ((1 - t) / direction.norm()) + pole * (t / pole.norm());
    }
};

bool solveSpatial(Vec3 upper, Vec3 lower, Vec3 pole, Vec3 target, Pose& pose, const Pose* initial) {
    if (initial) {
        const Vec3 start = initial->shoulder.apply(upper + initial->elbow.apply(lower));
        // The pole may be rounded or ambiguous at extension. Returning to the
        // exact starting point must also recover the original elbow and twist.
        if ((target - start).norm() < 1e-10) {
            pose = *initial;
            return true;
        }
    }
    const double a = upper.norm(), b = lower.norm(), radius = target.norm();
    if (!(radius > 1e-9 && radius <= a + b + 1e-12 && radius >= std::abs(a - b) - 1e-12))
        return false;
    const Vec3 axis = target * (1 / radius);
    const Vec3 bend = pole - axis * axis.dot(pole);
    if (!(bend.norm() > 1e-8 * pole.norm())) return false;

    // Intersect the two reach spheres, then pick the point facing the pole.
    const double along = (a * a - b * b + radius * radius) / (2 * radius);
    const double height = std::sqrt(std::max(0.0, a * a - along * along));
    const Vec3 elbow = axis * along + bend * (height / bend.norm());
    if (!swing(upper, elbow, pose.shoulder, initial ? &initial->shoulder : nullptr)) return false;
    const Vec3 localForearm = pose.shoulder.inverse().apply(target - elbow);
    if (!swing(lower, localForearm, pose.elbow, initial ? &initial->elbow : nullptr)) return false;
    const Vec3 wrist = pose.shoulder.apply(upper + pose.elbow.apply(lower));
    return (target - wrist).norm() < 1e-9;
}

int spatial(bool posed) {
    Vec3 upper, lower, pole;
    if (!(std::cin >> upper >> lower >> pole) ||
        !(upper.norm() > 1e-9 && lower.norm() > 1e-9 && pole.norm() > 1e-9)) return 1;
    // --posed appends two local XYZW quaternions to the --spatial header.
    // Targets and results remain absolute, including the return to the start.
    Pose initial{};
    if (posed && (!readInitial(initial.shoulder) || !readInitial(initial.elbow))) return 1;
    const Pose* reference = posed ? &initial : nullptr;
    std::cout << std::setprecision(17) << "READY" << std::endl;
    int count;
    while (std::cin >> count) {
        if (count < 2 || count > 4096) return 2;
        std::vector<Vec3> targets(count);
        for (auto& target : targets)
            if (!(std::cin >> target)) return 3;
        std::vector<Pose> poses(count);
        bool valid = true;
        const BendPath path(upper, lower, reference, targets);
        Vec3 previousNormal = path.wrist.cross(path.direction);
        for (int i = 0; i < count; ++i) {
            Pose& pose = poses[i];
            const Vec3 target = targets[i];
            const Vec3 bend = posed ? path.poleAt(target, pole) : pole;
            if (!solveSpatial(upper, lower, bend, target, pose, reference)) {
                valid = false;
                continue;
            }
            if (posed) {
                // A pole crossing between samples can flip the elbow even if
                // each endpoint is individually reachable.
                const Vec3 normal = target.cross(pose.shoulder.apply(upper));
                if (normal.norm() > 1e-9) {
                    if (previousNormal.dot(normal) < 0) valid = false;
                    previousNormal = normal;
                }
            }
        }
        if (!valid) {
            std::cout << "UNREACHABLE_OR_OUT_OF_RANGE" << std::endl;
            continue;
        }
        std::cout << count;
        for (const auto& pose : poses) std::cout << ' ' << pose.shoulder << ' ' << pose.elbow;
        std::cout << std::endl;
    }
    return std::cin.eof() ? 0 : 4;
}
}  // namespace

int main(int argc, char** argv) {
    if (argc == 1) return planar();
    if (argc == 2 && std::string(argv[1]) == "--bend-predict") return bendPredict();
    if (argc == 2 && std::string(argv[1]) == "--elbow-check") return elbowCheck();
    if (argc == 2 && std::string(argv[1]) == "--spatial") return spatial(false);
    if (argc == 2 && std::string(argv[1]) == "--posed") return spatial(true);
    return 1;
}
