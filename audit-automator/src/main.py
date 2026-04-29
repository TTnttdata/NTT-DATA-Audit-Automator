# src/main.py
import argparse
import logging
import asyncio
import json

from .config import get_config
from .logging_setup import setup_logging
from .clients.gcs_client import GcsClient
from .clients.ai_client import AiClient

async def main_async():
    """
    Asynchronous main function to handle all pipeline operations.
    """
    parser = argparse.ArgumentParser(
        description="BSI Grundschutz Audit Automation Pipeline."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    
    group.add_argument(
        '--scan-previous-report',
        action='store_true',
        help='Run the stage to scan a previous audit report.'
    )
    group.add_argument(
        '--run-gs-check-extraction',
        action='store_true',
        help='Run only the Grundschutz-Check data extraction and mapping stage.'
    )
    group.add_argument(
        '--run-stage',
        type=str,
        help='Run a single audit stage (e.g., --run-stage Chapter-1).'
    )
    group.add_argument(
        '--run-all-stages',
        action='store_true',
        help='Run all audit generation stages sequentially.'
    )
    group.add_argument(
        '--generate-report',
        action='store_true',
        help='Assemble the final report from completed stage stubs.'
    )
    group.add_argument(
        '--normalize-docs',
        action='store_true',
        help='Normalize supported source documents (TXT/DOCX/XLSX) from GCS into canonical JSON (full + redacted).'
    )
    group.add_argument(
        '--normalize-docs-sharepoint',
        action='store_true',
        help='Normalize supported SharePoint source documents (TXT/DOCX/XLSX) into canonical JSON (full + redacted).'
    )
    group.add_argument(
        '--m365-healthcheck',
        action='store_true',
        help='Verify Microsoft Graph/SharePoint connectivity and permissions (token, site, drive, folder listing).'
    )
    group.add_argument(
        '--export-controls',
        action='store_true',
        help='Export framework controls from a control catalog provider into JSON (Phase 0/1 foundation).'
    )
    group.add_argument(
        '--evaluate-assurance',
        action='store_true',
        help='Evaluate NIST SP 800-63-4 style assurance target against evidence signals JSON (deterministic rules).'
    )
    group.add_argument(
        '--validate-mapping',
        action='store_true',
        help='Validate a mapping artifact against exported controls and compute coverage.'
    )
    group.add_argument(
        '--extract-evidence-signals',
        action='store_true',
        help='Extract NIST 800-63-4 EvidenceSignals from a local normalized JSON document using regex heuristics (offline baseline).'
    )
    group.add_argument(
        '--extract-evidence-signals-batch',
        action='store_true',
        help='Batch extract EvidenceSignals from many normalized JSON docs (local dir or GCS prefix), aggregate + dedupe by kind.'
    )
    group.add_argument(
        '--run-assurance-from-batch',
        action='store_true',
        help='One-command: batch extract evidence signals then run deterministic assurance evaluation.'
    )
    group.add_argument(
        '--link-signals-to-controls',
        action='store_true',
        help='Link extracted EvidenceSignals to control IDs (deterministic rules) and produce a control coverage report.'
    )
    group.add_argument(
        '--build-control-evidence-matrix',
        action='store_true',
        help='Build a Control Evidence Matrix (per-control evidence items with source refs + confidence) using a linking artifact.'
    )

    parser.add_argument(
        '--framework',
        type=str,
        default='bsi',
        help="Framework to use with --export-controls (default: bsi). Supported: bsi, dora, nist_800_53."
    )
    parser.add_argument(
        '--controls-output',
        type=str,
        default='output/intermediate/control_catalog/controls.json',
        help='Output path for --export-controls (local filesystem).'
    )

    parser.add_argument(
        '--assurance-input',
        type=str,
        default='',
        help='Path to an assurance input JSON file for --evaluate-assurance.'
    )
    parser.add_argument(
        '--assurance-output',
        type=str,
        default='output/intermediate/assurance/assurance_result.json',
        help='Output path for --evaluate-assurance result JSON.'
    )
    parser.add_argument(
        '--min-confidence',
        type=float,
        default=0.6,
        help='Minimum confidence for deterministic assurance evaluation.'
    )
    parser.add_argument(
        '--assurance-target',
        type=str,
        default='',
        help="Inline JSON for assurance target, e.g. '{\"aal\":\"AAL2\"}'. Used by --run-assurance-from-batch."
    )
    parser.add_argument(
        '--assurance-report-output',
        type=str,
        default='output/intermediate/assurance/assurance_batch_report.json',
        help='Output path for combined batch extraction + assurance report JSON.'
    )
    parser.add_argument(
        '--frameworks',
        type=str,
        default='nist_800_53,dora',
        help="Comma-separated target frameworks for --link-signals-to-controls (default: 'nist_800_53,dora')."
    )
    parser.add_argument(
        '--control-link-report-output',
        type=str,
        default='output/intermediate/control_linking/control_link_report.json',
        help='Output path for signals->controls linking report.'
    )
    parser.add_argument(
        '--signal-control-linking-artifact',
        type=str,
        default='audit-automator/assets/json/signal_to_control_linking_bsi_mvp.json',
        help='Path to signal->control linking artifact JSON.'
    )
    parser.add_argument(
        '--control-evidence-matrix-output',
        type=str,
        default='output/intermediate/control_linking/control_evidence_matrix.json',
        help='Output path for control evidence matrix JSON.'
    )
    parser.add_argument(
        '--controls-framework',
        type=str,
        default='bsi',
        help="Controls framework for evidence matrix (default: bsi). Currently supported: bsi."
    )

    parser.add_argument(
        '--mapping-input',
        type=str,
        default='',
        help='Path to a mapping artifact JSON file for --validate-mapping.'
    )
    parser.add_argument(
        '--from-controls',
        type=str,
        default='',
        help='Path to exported controls JSON for the mapping from_framework (produced by --export-controls).'
    )
    parser.add_argument(
        '--to-controls',
        type=str,
        default='',
        help='Path to exported controls JSON for the mapping to_framework (produced by --export-controls).'
    )
    parser.add_argument(
        '--mapping-report-output',
        type=str,
        default='output/intermediate/mapping/mapping_report.json',
        help='Output path for mapping validation report.'
    )

    parser.add_argument(
        '--normalized-doc-input',
        type=str,
        default='',
        help='Path to a single normalized document JSON file to analyze with --extract-evidence-signals.'
    )
    parser.add_argument(
        '--signals-output',
        type=str,
        default='output/intermediate/assurance/extracted_signals.json',
        help='Output path for extracted EvidenceSignals JSON.'
    )

    parser.add_argument(
        '--batch-input',
        type=str,
        default='',
        help='Local directory/file path OR GCS prefix for --extract-evidence-signals-batch (e.g., output/normalized or normalized/customer/).'
    )
    parser.add_argument(
        '--batch-source',
        type=str,
        default='local',
        help="Batch input source: 'local' or 'gcs' (requires config/env for gcs)."
    )
    parser.add_argument(
        '--no-recursive',
        action='store_true',
        help='Disable recursive traversal for local dir or GCS prefix.'
    )
    parser.add_argument(
        '--per-doc-signals-dir',
        type=str,
        default='',
        help='Optional directory to write per-document extracted signals JSON.'
    )
    parser.add_argument(
        '--use-llm',
        action='store_true',
        help='Use LLM extraction path (AiClient) instead of regex heuristics (requires GCP config).'
    )
    parser.add_argument(
        '--llm-model',
        type=str,
        default='',
        help='Optional model override for LLM evidence extraction (e.g., gemini-2.5-flash).'
    )
    parser.add_argument(
        '--max-files',
        type=int,
        default=2000,
        help='Max number of JSON files to process from GCS prefix (safety guard).'
    )

    parser.add_argument(
        '--force',
        action='store_true',
        help='Force re-running of completed stages and re-classification of source documents.'
    )

    args = parser.parse_args()

    # These modes should work without any GCP env/config. They use only Microsoft Graph env vars.
    if args.m365_healthcheck or args.normalize_docs_sharepoint:
        if args.m365_healthcheck:
            from .clients.m365_sharepoint_client import M365SharePointClient

            sp = M365SharePointClient.from_env()
            result = sp.healthcheck()
            print(result)
            return

        from .clients.m365_sharepoint_client import M365SharePointClient
        from .ingestion.sharepoint_normalizer import normalize_sharepoint_sources

        sp = M365SharePointClient.from_env()
        summary = normalize_sharepoint_sources(sp=sp, write_redacted=True)
        print(summary)
        return

    # Phase 1A: Evaluate assurance (no GCP required; deterministic rules).
    if args.evaluate_assurance:
        from dataclasses import asdict
        from pathlib import Path

        if not args.assurance_input:
            raise ValueError("--assurance-input is required with --evaluate-assurance")

        input_path = Path(args.assurance_input)
        payload = json.loads(input_path.read_text(encoding="utf-8"))

        from .assurance.nist_800_63_4_models import AssuranceTarget, EvidenceSignal
        from .assurance.nist_800_63_4_rules import evaluate_assurance, assurance_result_to_dict

        target = AssuranceTarget(**(payload.get("target") or {}))
        signals = [EvidenceSignal(**s) for s in (payload.get("signals") or [])]

        result = evaluate_assurance(target=target, signals=signals, min_confidence=float(payload.get("min_confidence", 0.6)))

        out_path = Path(args.assurance_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(assurance_result_to_dict(result), ensure_ascii=False, indent=2), encoding="utf-8")
        print({"output": str(out_path), "gaps": len(result.gaps)})
        return

    # Phase 4A: One-command Batch -> Assurance evaluation.
    if args.run_assurance_from_batch:
        from pathlib import Path

        if not args.batch_input:
            raise ValueError("--batch-input is required with --run-assurance-from-batch")

        recursive = not args.no_recursive
        target = json.loads(args.assurance_target) if args.assurance_target else None

        if args.batch_source == "local":
            from .assurance.pipeline import run_assurance_from_batch

            report = run_assurance_from_batch(
                batch_source="local",
                batch_input=args.batch_input,
                recursive=recursive,
                min_confidence=float(args.min_confidence),
                target=target,
                signals_output=args.signals_output,
                assurance_output=args.assurance_output,
            )
        else:
            if args.batch_source != "gcs":
                raise ValueError("--batch-source must be 'local' or 'gcs'")
            config = get_config()
            setup_logging(config)
            gcs_client = GcsClient(config)

            from .assurance.pipeline import run_assurance_from_batch

            report = run_assurance_from_batch(
                batch_source="gcs",
                batch_input=args.batch_input,
                recursive=recursive,
                min_confidence=float(args.min_confidence),
                target=target,
                signals_output=args.signals_output,
                assurance_output=args.assurance_output,
                gcs_client=gcs_client,
            )

        out_path = Path(args.assurance_report_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            {
                "output": str(out_path),
                "docs": report.get("extraction", {}).get("docs_processed"),
                "signals": len(report.get("signals") or []),
                "gaps": len((report.get("assurance_result") or {}).get("gaps") or []),
            }
        )
        return

    # Phase 4B: Link evidence signals to controls (deterministic) + coverage report.
    if args.link_signals_to_controls:
        from pathlib import Path

        # Input: signals JSON produced by extraction, or assurance report which contains signals.
        in_path = Path(args.signals_output)
        if not in_path.exists():
            raise ValueError(f"signals file not found: {in_path}. Run extraction first or set --signals-output accordingly.")

        payload = json.loads(in_path.read_text(encoding="utf-8"))
        signals_payload = payload.get("signals") if isinstance(payload, dict) else None
        if signals_payload is None:
            raise ValueError("signals JSON must contain top-level 'signals' array")

        from .assurance.nist_800_63_4_models import EvidenceSignal
        from .control_linking.signal_to_control_rules import compute_control_coverage, link_signals_to_controls

        signals = [EvidenceSignal(**s) for s in (signals_payload or [])]

        target_fws = {x.strip() for x in (args.frameworks or "").split(",") if x.strip()}
        linked = link_signals_to_controls(signals, target_frameworks=target_fws)
        coverage = compute_control_coverage(linked)

        report = {
            "input_signals": str(in_path),
            "target_frameworks": sorted(target_fws),
            "linked": {
                k: [{"framework": r.framework, "source_id": r.source_id, "rationale": r.rationale} for r in v] for k, v in linked.items()
            },
            "coverage": coverage,
        }

        out_path = Path(args.control_link_report_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print({"output": str(out_path), "kinds_linked": len(linked), "frameworks": sorted(target_fws)})
        return

    # Phase 5A: Build Control Evidence Matrix using linking artifact + BSI control catalog.
    if args.build_control_evidence_matrix:
        from pathlib import Path

        in_path = Path(args.signals_output)
        if not in_path.exists():
            raise ValueError(f"signals file not found: {in_path}. Run extraction first or set --signals-output accordingly.")

        payload = json.loads(in_path.read_text(encoding="utf-8"))
        signals_payload = payload.get("signals") if isinstance(payload, dict) else None
        if signals_payload is None:
            raise ValueError("signals JSON must contain top-level 'signals' array")

        if args.controls_framework != "bsi":
            raise ValueError("Only --controls-framework bsi is supported for now.")

        from .assurance.nist_800_63_4_models import EvidenceSignal
        from .control_catalog.bsi_oscal_provider import BsiOscalProvider
        from .control_linking.control_evidence_matrix import build_control_evidence_matrix
        from .control_linking.linking_artifact import load_signal_to_control_linking_artifact

        linking = load_signal_to_control_linking_artifact(args.signal_control_linking_artifact)
        if linking.framework != "bsi":
            raise ValueError(f"Linking artifact framework mismatch: expected 'bsi', got '{linking.framework}'")

        signals = [EvidenceSignal(**s) for s in (signals_payload or [])]

        provider = BsiOscalProvider()
        controls = list(provider.iter_controls())

        matrix = build_control_evidence_matrix(
            controls=controls,
            signals=signals,
            linking=linking,
            min_confidence=float(args.min_confidence),
        )

        out_path = Path(args.control_evidence_matrix_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(matrix, ensure_ascii=False, indent=2), encoding="utf-8")
        print({"output": str(out_path), "controls": matrix["stats"]["controls_total"], "with_evidence": matrix["stats"]["controls_with_evidence"]})
        return

    # Phase 2: Validate mapping artifacts (no GCP required; deterministic).
    if args.validate_mapping:
        from pathlib import Path

        if not args.mapping_input or not args.from_controls or not args.to_controls:
            raise ValueError("--mapping-input, --from-controls, and --to-controls are required with --validate-mapping")

        from .mapping.engine import compute_coverage, load_mapping_artifact, validate_mapping_artifact

        artifact = load_mapping_artifact(args.mapping_input)

        from_payload = json.loads(Path(args.from_controls).read_text(encoding="utf-8"))
        to_payload = json.loads(Path(args.to_controls).read_text(encoding="utf-8"))

        from_ids = {c["ref"]["source_id"] for c in (from_payload.get("controls") or [])}
        to_ids = {c["ref"]["source_id"] for c in (to_payload.get("controls") or [])}

        errors, stats = validate_mapping_artifact(artifact, from_control_ids=from_ids, to_control_ids=to_ids)
        coverage = compute_coverage(artifact, from_control_ids=from_ids)

        report = {
            "artifact": {
                "version": artifact.version,
                "from_framework": artifact.from_framework,
                "to_framework": artifact.to_framework,
            },
            "stats": stats,
            "coverage": coverage,
            "errors": errors,
        }

        out_path = Path(args.mapping_report_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        print({"output": str(out_path), "errors": len(errors), "from_coverage": coverage.get("from_coverage")})
        return

    # Phase 3A: Extract evidence signals (offline heuristic baseline).
    if args.extract_evidence_signals:
        from pathlib import Path

        if not args.normalized_doc_input:
            raise ValueError("--normalized-doc-input is required with --extract-evidence-signals")

        doc_path = Path(args.normalized_doc_input)
        payload = json.loads(doc_path.read_text(encoding="utf-8"))

        from .assurance.evidence_extractor_regex import extract_from_normalized_document_payload, signals_to_jsonable

        signals = extract_from_normalized_document_payload(payload, source_ref=str(doc_path))

        out_path = Path(args.signals_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"signals": signals_to_jsonable(signals)}, ensure_ascii=False, indent=2), encoding="utf-8")

        print({"output": str(out_path), "signals": len(signals)})
        return

    # Phase 3B: Batch extraction + aggregation/deduping.
    if args.extract_evidence_signals_batch:
        from dataclasses import asdict
        from pathlib import Path

        if not args.batch_input:
            raise ValueError("--batch-input is required with --extract-evidence-signals-batch")

        recursive = not args.no_recursive

        # Local batch (no GCP required by default; optional LLM path requires config)
        if args.batch_source == "local":
            if args.use_llm:
                config = get_config()
                setup_logging(config)
                ai_client = AiClient(config)

                from pathlib import Path

                from .assurance.evidence_extractor_llm import extract_evidence_signals_llm

                all_signals = []
                docs = 0
                errors = []

                p = Path(args.batch_input)
                candidates = [p] if p.is_file() else list(p.glob("**/*.json" if recursive else "*.json"))

                for fp in candidates:
                    if not fp.is_file() or fp.suffix.lower() != ".json":
                        continue
                    try:
                        payload = json.loads(fp.read_text(encoding="utf-8"))
                        sigs = await extract_evidence_signals_llm(
                            ai_client=ai_client,
                            normalized_payload=payload,
                            source_ref=str(fp),
                            model_override=(args.llm_model or None),
                        )
                        docs += 1
                        all_signals.extend(sigs)

                        if args.per_doc_signals_dir:
                            out_dir = Path(args.per_doc_signals_dir)
                            out_dir.mkdir(parents=True, exist_ok=True)
                            out = out_dir / (fp.stem + ".signals.json")
                            out.write_text(json.dumps({"signals": [asdict(s) for s in sigs]}, ensure_ascii=False, indent=2), encoding="utf-8")

                    except Exception as e:
                        errors.append(f"{fp}: {e}")

                # Dedup: reuse deterministic logic by calling helper from evidence_batch
                from .assurance.evidence_batch import _dedupe_best_signal

                deduped = list(_dedupe_best_signal(all_signals).values())
                stats = {"docs_processed": docs, "signals_raw": len(all_signals), "signals_deduped": len(deduped), "errors": errors}

            else:
                from .assurance.evidence_batch import extract_signals_local_batch

                deduped, stats = extract_signals_local_batch(
                    input_path=args.batch_input,
                    recursive=recursive,
                    per_doc_output_dir=(args.per_doc_signals_dir or None),
                )

            out_path = Path(args.signals_output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps({"signals": [asdict(s) for s in deduped], "stats": stats}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print({"output": str(out_path), "signals_deduped": len(deduped), "docs": stats.get("docs_processed"), "errors": len(stats.get("errors") or [])})
            return

        # GCS / LLM require config
        if args.batch_source != "gcs":
            raise ValueError("--batch-source must be 'local' or 'gcs'")

        # For GCS access we need the standard configuration.
        config = get_config()
        setup_logging(config)
        gcs_client = GcsClient(config)

        if args.use_llm:
            ai_client = AiClient(config)

            # LLM path currently supports LOCAL docs via --batch-source local.
            # For GCS we implement regex path (deterministic) to avoid pulling huge texts into prompts by default.
            # You can extend this later with chunking + prompt budgeting.
            raise NotImplementedError("LLM batch extraction is currently supported for local batch. Use --batch-source local --use-llm.")

        from .assurance.evidence_batch import extract_signals_gcs_batch

        deduped, stats = extract_signals_gcs_batch(
            gcs_client=gcs_client,
            prefix=args.batch_input,
            recursive=recursive,
            max_files=int(args.max_files),
        )

        out_path = Path(args.signals_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps({"signals": [asdict(s) for s in deduped], "stats": stats}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print({"output": str(out_path), "signals_deduped": len(deduped), "docs": stats.get("docs_processed"), "errors": len(stats.get("errors") or [])})
        return

    # Phase 0/1: Export controls (no GCP required; reads shipped assets).
    if args.export_controls:
        from dataclasses import asdict
        from pathlib import Path

        if args.framework == "bsi":
            from .control_catalog.bsi_oscal_provider import BsiOscalProvider

            provider = BsiOscalProvider()
        elif args.framework == "dora":
            from .control_catalog.dora_provider import DoraDerivedControlsProvider

            provider = DoraDerivedControlsProvider()
        elif args.framework == "nist_800_53":
            from .control_catalog.nist_800_53_provider import Nist80053CuratedProvider

            provider = Nist80053CuratedProvider()
        else:
            raise ValueError(f"Unsupported framework: {args.framework}. Currently supported: bsi, dora, nist_800_53")

        controls = [asdict(c) for c in provider.iter_controls()]

        out_path = Path(args.controls_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"framework": args.framework, "controls": controls}, ensure_ascii=False, indent=2), encoding="utf-8")
        print({"exported_controls": len(controls), "output": str(out_path)})
        return

    # For all remaining tasks we need the standard GCP-backed configuration.
    config = get_config()
    setup_logging(config)

    gcs_client = GcsClient(config)
    ai_client = AiClient(config)

    if args.normalize_docs:
        from .ingestion.gcs_normalizer import normalize_gcs_sources

        summary = normalize_gcs_sources(gcs=gcs_client, source_prefix=config.source_prefix, write_redacted=True)
        print(summary)
        return


    if args.generate_report:
        logging.info("Starting final report assembly...")
        from .audit.report_generator import ReportGenerator

        generator = ReportGenerator(config, gcs_client)
        await generator.assemble_report()
        return

    # For all other tasks, we need the RagClient (Document Finder)
    from .clients.rag_client import RagClient
    from .audit.controller import AuditController

    logging.info("Initializing Document Finder Client...")
    try:
        rag_client = await RagClient.create(config, gcs_client, ai_client, force_remap=args.force)
    except Exception as e:
        logging.critical(f"Failed to initialize the Document Finder client. This can happen if no source documents are present. Error: {e}", exc_info=True)
        exit(1)

    controller = AuditController(config, gcs_client, ai_client, rag_client)

    if args.scan_previous_report:
        await controller.run_single_stage("Scan-Report", force_overwrite=args.force)
    elif args.run_gs_check_extraction:
        await controller.run_single_stage("Grundschutz-Check-Extraction", force_overwrite=args.force)
    elif args.run_stage:
        await controller.run_single_stage(args.run_stage, force_overwrite=args.force)
    elif args.run_all_stages:
        await controller.run_all_stages(force_overwrite=args.force)


def main():
    """
    Main entry point for the BSI Audit Automator.
    Parses command-line arguments and runs the appropriate async task.
    """
    try:
        asyncio.run(main_async())
        logging.info("Pipeline step completed successfully.")
    except Exception as e:
        logging.critical(f"A critical error occurred in the pipeline: {e}", exc_info=True)
        exit(1)

if __name__ == "__main__":
    main()
