# src/main.py
import argparse
import logging
import asyncio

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
