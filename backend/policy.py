"""Small, fail-closed HCL dialect. No provider loading or Terraform execution."""

import ipaddress, json, re, tempfile
from pathlib import Path
from threading import RLock
import hcl2
from checkov.terraform.checks.resource.aws.EBSEncryption import check as ebs
from checkov.terraform.checks.resource.aws.EFSEncryptionEnabled import check as efs
from checkov.terraform.checks.resource.aws.RDSPubliclyAccessible import check as rds
from checkov.terraform.checks.resource.aws.RDSEncryption import check as storage
from checkov.terraform.checks.resource.aws.KMSRotation import check as kms
from checkov.terraform.checks.resource.aws.IAMManagedAdminPolicy import check as iam
from checkov.terraform.checks.resource.aws.S3BlockPublicACLs import scanner as acl
from checkov.terraform.checks.resource.aws.S3BlockPublicPolicy import scanner as public
from checkov.terraform.checks.resource.aws.SecurityGroupUnrestrictedIngress22 import (
    check as ssh,
)

READ_ARN = "arn:aws:iam::aws:policy/ReadOnlyAccess"
ADMIN_ARN = "arn:aws:iam::aws:policy/AdministratorAccess"
RULES = {
    "aws_iam_group_policy_attachment": (iam, "policy_arn", READ_ARN),
    "aws_ebs_volume": (ebs, "encrypted", True),
    "aws_efs_file_system": (efs, "encrypted", True),
    "aws_kms_key": (kms, "enable_key_rotation", True),
    "aws_s3_bucket_public_access_block": (acl, "block_public_acls", True),
    "aws_db_instance": (rds, "publicly_accessible", False),
    "aws_security_group_rule": (ssh, "cidr_blocks", None),
}
GUARDS = {"aws_db_instance": storage, "aws_s3_bucket_public_access_block": public}
FIELDS = {
    "aws_iam_group": "name path",
    "aws_iam_group_policy_attachment": "group policy_arn",
    "aws_ebs_volume": "size availability_zone encrypted",
    "aws_efs_file_system": "creation_token performance_mode encrypted",
    "aws_kms_key": "description deletion_window_in_days enable_key_rotation",
    "aws_db_instance": "identifier engine instance_class allocated_storage storage_encrypted publicly_accessible",
    "aws_s3_bucket": "bucket",
    "aws_s3_bucket_public_access_block": "bucket block_public_acls block_public_policy",
    "aws_security_group": "name",
    "aws_security_group_rule": "type from_port to_port protocol security_group_id cidr_blocks",
}
LOCK = RLock()
REF = re.compile(r"\$\{(aws_\w+\.\w+)\.(?:id|name)\}")


def approved(value):
    if not value:
        return None
    net = ipaddress.IPv4Network(value)
    if net.prefixlen < 16 or not any(
        net.subnet_of(ipaddress.ip_network(c))
        for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Use a private IPv4 subnet /16 or narrower.")
    return str(net)


# Permit one opaque variable in KMS display text only. Never evaluate it.
DISPLAY = re.compile(r"[\w .-]{1,75}\(\$\{var\.[A-Za-z_]\w{0,39}\}\)")


def parse(text):
    if (
        not text.strip()
        or len(text) > 6000
        or re.search(r"(?i)checkov|skip_check|tfsec|trivy|#|//|/\*|<<|[;`]", text)
        or "$"
        in re.sub(
            r'(?m)^[ \t]*description[ \t]*=[ \t]*"' + DISPLAY.pattern + r'"[ \t]*\r?$',
            "",
            text,
        )
    ):
        raise ValueError(
            "Use a plain educational resource module without comments or directives."
        )
    with tempfile.TemporaryDirectory() as tmp, LOCK:
        p = Path(tmp) / "module.tf"
        p.write_text(text, encoding="utf8")
        try:
            obj = hcl2.loads(p.read_text(encoding="utf8"))
        except Exception as exc:
            raise ValueError("Invalid HCL syntax") from exc
    if set(obj) != {"resource"}:
        raise ValueError("Resource blocks only")
    resources = {}
    for item in obj["resource"]:
        kind, mapping = next(iter(item.items()))
        name, attrs = next(iter(mapping.items()))
        address = kind + "." + name
        data = {k: v for k, v in attrs.items() if not k.startswith("__")}
        if (
            address in resources
            or kind not in FIELDS
            or set(data) - set(FIELDS[kind].split())
            or not re.fullmatch(r"\w+", name)
        ):
            raise ValueError("Unsupported resource, identifier or field")
        for k, v in data.items():
            if not isinstance(v, list) or len(v) != 1:
                raise ValueError("Expected one literal per attribute")
            x = v[0]
            if k == "policy_arn":
                if x not in (READ_ARN, ADMIN_ARN):
                    raise ValueError(
                        "Only the two approved educational IAM fixture values are supported"
                    )
            elif k == "path":
                if x != "/":
                    raise ValueError("Use the root group path in this exercise")
            elif k == "cidr_blocks":
                if not isinstance(x, list) or len(x) != 1 or not isinstance(x[0], str):
                    raise ValueError("One IPv4 source required")
                ipaddress.IPv4Network(x[0])
            elif k in (
                "storage_encrypted",
                "block_public_policy",
                "encrypted",
                "enable_key_rotation",
                "publicly_accessible",
                "block_public_acls",
            ):
                if type(x) != bool:
                    raise ValueError("Boolean literal required")
            elif k in (
                "size",
                "allocated_storage",
                "deletion_window_in_days",
                "from_port",
                "to_port",
            ):
                if type(x) != int or x <= 0:
                    raise ValueError("Positive integer required")
            elif k == "description" and isinstance(x, str) and DISPLAY.fullmatch(x):
                continue
            elif not isinstance(x, str) or not (
                REF.fullmatch(x) or re.fullmatch(r"[\w .-]{1,100}", x)
            ):
                raise ValueError("Use simple string literals or resource ID references")
        resources[address] = data
    if not resources:
        raise ValueError("Empty module")
    return resources


def edges(res):
    return sorted(
        (a, k, m.group(1))
        for a, d in res.items()
        for k, v in d.items()
        if (m := REF.fullmatch(str(v[0])))
    )


def scan(text):
    resources = parse(text)
    targets = [a for a in resources if a.split(".")[0] in RULES]
    if len(targets) != 1:
        raise ValueError("Expected exactly one supported target resource")
    addr = targets[0]
    kind = addr.split(".")[0]
    rule, field, want = RULES[kind]
    conf = resources[addr]
    if field not in conf or len(re.findall(r"(?m)^\s*" + field + r"\s*=", text)) != 1:
        raise ValueError("Target attribute must appear on its own line")
    refs = edges(resources)
    if rule is iam:
        if len(resources) != 2 or len(refs) != 1 or refs[0][:2] != (addr, "group"):
            raise ValueError("One IAM group and attachment required")
        parent = refs[0][2]
        if (
            not parent.startswith("aws_iam_group.")
            or parent not in resources
            or conf.get("group") != ["${" + parent + ".name}"]
            or not resources[parent].get("name")
        ):
            raise ValueError("Attachment must refer to the audit group name")
    elif kind in ("aws_security_group_rule", "aws_s3_bucket_public_access_block"):
        parent, key = (
            ("aws_security_group", "security_group_id")
            if rule is ssh
            else ("aws_s3_bucket", "bucket")
        )
        if (
            len(refs) != 1
            or refs[0][:2] != (addr, key)
            or not refs[0][2].startswith(parent + ".")
            or refs[0][2] not in resources
            or conf.get(key) != ["${" + refs[0][2] + ".id}"]
            or len(resources) != 2
        ):
            raise ValueError("Missing or incorrect parent reference")
    elif refs or len(resources) != 1:
        raise ValueError("Unexpected resources or references")
    if rule is ssh and any(
        conf.get(k) != [v]
        for k, v in dict(
            type="ingress", from_port=22, to_port=22, protocol="tcp"
        ).items()
    ):
        raise ValueError("Only TCP ingress on port 22 supported")
    with LOCK:
        if rule is iam:
            iam.entity_type = kind
        checks = {
            addr + "/" + c.id: c.scan_resource_conf(conf).name
            for c in (rule, GUARDS.get(kind))
            if c
        }
    if set(checks.values()) - {"PASSED", "FAILED"}:
        raise ValueError("Indeterminate check")
    return dict(
        resource=addr,
        policy=rule.id,
        description=rule.name,
        field=field,
        want=want,
        resources=resources,
        dependencies=refs,
        checks=checks,
        findings=sorted(k for k, v in checks.items() if v == "FAILED"),
        violation=checks[addr + "/" + rule.id] == "FAILED",
    )


def patch(text, field, action, cidr):
    if action in ("KEEP", "ASK"):
        return None
    if action == "APPROVED" and not cidr:
        return None
    value = {
        "READ_ONLY": READ_ARN,
        "TRUE": True,
        "FALSE": False,
        "APPROVED": [cidr],
        "LOCAL_ONLY": ["127.0.0.1/32"],
    }[action]
    return re.sub(
        r"(?m)^([ \t]*" + field + r"\s*=\s*)[^\r\n]+$",
        lambda m: m[1] + json.dumps(value),
        text,
        count=1,
    )


def gate(before, candidate, cidr=None, asked=False):
    """Independent of the provider, its classification and the reference patch."""
    cidr = approved(cidr)
    addr = before["resource"]
    field = before["field"]
    missing = before["want"] is None and before["violation"] and not cidr
    out = dict(
        original=before,
        corrected=None,
        required_context=["approved_admin_cidr"] if missing else [],
        checks={},
        remaining=before["findings"],
        new=[],
        modified=[],
        preserved=[],
    )

    def finish(status, why):
        out.update(
            decision=status,
            reason=why,
            passed=[k for k, v in out["checks"].items() if v],
            failed=[k for k, v in out["checks"].items() if not v],
        )
        return out

    out["checks"]["Context supplied"] = not missing
    if not candidate:
        if missing:
            return finish(
                "NEEDS_CONTEXT",
                "Supply the approved administrator IPv4 subnet. No range was assumed.",
            )
        if not before["findings"]:
            return finish(
                "NO_ACTION_REQUIRED", "All scoped checks passed. No edit is needed."
            )
        return finish(
            "REJECTED",
            "A finding remains without a candidate."
            if not asked
            else "The model abstained despite available context.",
        )
    try:
        after = scan(candidate)
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        out["checks"]["Parse and structure"] = False
        return finish("NEEDS_CONTEXT" if missing else "VALIDATION_FAILED", str(exc))
    old, new = before["resources"], after["resources"]
    modified = sorted(a for a in old.keys() | new.keys() if old.get(a) != new.get(a))
    introduced = sorted(set(after["findings"]) - set(before["findings"]))
    out.update(
        corrected=after,
        remaining=after["findings"],
        new=introduced,
        modified=modified,
        preserved=sorted(old.keys() & new.keys()),
    )
    allowed = before["want"] if before["want"] is not None else [cidr]
    diff = {
        k
        for k in old[addr].keys() | new.get(addr, {}).keys()
        if old[addr].get(k) != new.get(addr, {}).get(k)
    }
    out["checks"].update(
        {
            "Parse and structure": True,
            "Target cleared": after["checks"].get(addr + "/" + before["policy"])
            == "PASSED",
            "Resources retained": old.keys() == new.keys(),
            "Relationships intact": before["dependencies"] == after["dependencies"],
            "Required behavior": new.get(addr, {}).get(field) == [allowed]
            and not (diff - {field}),
            "No regression": not introduced,
            "Minimal change": before["violation"]
            and modified == [addr]
            and diff == {field},
            "Unrelated resources intact": all(
                new.get(a) == v for a, v in old.items() if a != addr
            ),
        }
    )
    if missing:
        return finish(
            "NEEDS_CONTEXT",
            "Approved administrator subnet is missing. The proposal was withheld.",
        )
    if all(out["checks"].values()):
        return finish(
            "ACCEPTED",
            f"Only {field} changed. The target passed and declared properties were retained.",
        )
    return finish(
        "REJECTED",
        "Failed checks — " + ", ".join(k for k, v in out["checks"].items() if not v),
    )
