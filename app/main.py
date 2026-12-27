from fastapi import FastAPI, HTTPException, Depends

from sqlalchemy.orm import Session

from app.crawler.config_loader import load_competitors
from app.crawler.service import CompetitorCrawler
from app.intelligence.api import router as intelligence_router
from app.reporting.api import router as reporting_router

from app.database.connection import get_db

from app.database.operations import (
    persist_crawl_result,
    list_database_competitors,
    get_competitor_pages,
    get_crawl_run,
    get_page_snapshots,
    get_competitor_changes,
)

app = FastAPI(
    title="Competitive Intelligence System",
    description="An automated AI-powered competitive intelligence platform.",
    version="1.0.0",
)

app.include_router(intelligence_router)
app.include_router(reporting_router)

@app.get("/")
def root():

    return {
        "message": "Competitive Intelligence System is running!",
        "status": "operational",
    }


@app.get("/health")
def health_check():

    return {"status": "healthy"}


@app.get("/competitors")
def get_competitors():

    try:
        return load_competitors()

    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/crawl/{competitor_name}")
def crawl_competitor(
    competitor_name: str,
    db: Session = Depends(get_db),
):

    try:

        competitors = load_competitors()

        competitor = next(
            (
                item
                for item in competitors
                if item.name.casefold() == competitor_name.casefold()
            ),
            None,
        )

        if competitor is None:
            raise HTTPException(
                status_code=404,
                detail="Competitor not found.",
            )

        crawler = CompetitorCrawler()

        crawl_result = crawler.crawl(competitor)

        persistence_result = persist_crawl_result(
            db,
            competitor,
            crawl_result,
        )

        return {
            "crawl_result": crawl_result,
            "database": persistence_result,
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/crawl")
def crawl_all_competitors(
    db: Session = Depends(get_db),
):

    try:

        competitors = load_competitors()

        crawler = CompetitorCrawler()

        results = []

        for competitor in competitors:

            crawl_result = crawler.crawl(competitor)

            persistence_result = persist_crawl_result(
                db,
                competitor,
                crawl_result,
            )

            results.append(
                {
                    "competitor_name": competitor.name,
                    "crawl_result": crawl_result,
                    "database": persistence_result,
                }
            )

        return {
            "competitors_processed": len(results),
            "results": results,
        }

    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.get("/database/competitors")
def database_competitors(
    db: Session = Depends(get_db),
):

    return list_database_competitors(db)


@app.get("/database/competitors/{competitor_name}/pages")
def database_competitor_pages(
    competitor_name: str,
    db: Session = Depends(get_db),
):

    pages = get_competitor_pages(db, competitor_name)

    if pages is None:
        raise HTTPException(
            status_code=404,
            detail="Competitor not found in database.",
        )

    return {
        "competitor_name": competitor_name,
        "pages": pages,
        "total_pages": len(pages),
    }


@app.get("/database/crawl-runs/{crawl_run_id}")
def database_crawl_run(
    crawl_run_id: int,
    db: Session = Depends(get_db),
):

    crawl_run = get_crawl_run(db, crawl_run_id)

    if crawl_run is None:
        raise HTTPException(
            status_code=404,
            detail="Crawl run not found.",
        )

    return crawl_run


@app.get("/database/pages/{page_id}/snapshots")
def database_page_snapshots(
    page_id: int,
    db: Session = Depends(get_db),
):

    snapshots = get_page_snapshots(db, page_id)

    if snapshots is None:
        raise HTTPException(
            status_code=404,
            detail="Page not found.",
        )

    return {
        "page_id": page_id,
        "snapshots": snapshots,
        "total_snapshots": len(snapshots),
    }


@app.get("/database/competitors/{competitor_name}/changes")
def database_competitor_changes(
    competitor_name: str,
    db: Session = Depends(get_db),
):

    changes = get_competitor_changes(
        db,
        competitor_name,
    )

    if changes is None:
        raise HTTPException(
            status_code=404,
            detail="Competitor not found.",
        )

    return {
        "competitor_name": competitor_name,
        "changes": changes,
        "total_changes": len(changes),
    }
