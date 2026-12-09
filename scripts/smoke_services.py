from database.connection import SessionLocal
from services.repository_service import list_repositories
from services.search_service import search_research, available_filter_values, similar_research
from services.comparison_service import compare_records
from services.analytics_service import (
    public_stats, domain_distribution, publication_trends, popular_topics,
    contributor_activity, geographic_records, revision_activity,
)
from services.knowledge_graph_service import list_entities, list_relationships, build_graph
from services.museum_service import list_collections, list_objects
from services.collaboration_service import list_discussions
from services.researcher_service import list_researchers, public_profile_stats
from services.assistant_service import answer_question
from database.models import User

with SessionLocal() as s:
    repos, total = list_repositories(s, per_page=10)
    print('repos', total, [r.id for r in repos])
    hits, meta = search_research(s, 'stratigraphy pottery')
    print('search hits', len(hits), [h.match_type for h in hits[:3]])
    print('filters', {k: len(v) for k, v in available_filter_values(s).items()})
    print('similar', len(similar_research(s, repos[0], limit=3)))
    cmp = compare_records(s, [repos[0].id, repos[1].id])
    print('compare', len(cmp.records), cmp.pairwise[0]['similarity'])
    print('stats', public_stats(s))
    print('domains', domain_distribution(s).to_dict('records'))
    print('trends', publication_trends(s).to_dict('records'))
    print('topics', popular_topics(s).to_dict('records')[:2])
    print('contributors', contributor_activity(s).to_dict('records')[:2])
    print('geo', geographic_records(s).to_dict('records')[:2])
    print('revisions', revision_activity(s).to_dict('records')[:2])
    print('entities', len(list_entities(s)), 'rels', len(list_relationships(s)))
    graph = build_graph(s)
    print('graph', graph.number_of_nodes(), graph.number_of_edges())
    print('collections', len(list_collections(s)), 'objects', len(list_objects(s)))
    print('discussions', len(list_discussions(s)))
    print('researchers', len(list_researchers(s)))
    user = s.get(User, 1)
    print('profile stats', public_profile_stats(s, user))
    answer = answer_question(s, 'What stratigraphic layers are described?')
    print('assistant', answer.answer_kind, len(answer.passages), answer.extract[:120].replace('\n', ' '))
