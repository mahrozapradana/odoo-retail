{
    'name': 'Graph View Multi-Measure',
    'summary': 'Extends the graph view to display multiple measures simultaneously (e.g. double bar chart)',
    'author': 'OurKernel',
    "maintainers": ["gustitammam"],
    # 'website': "https://ourkernel.com",
    'category': 'Technical',
    'version': '18.0.1.0.0',
    'license': 'LGPL-3',
    'depends': ['web'],
    'assets': {
        # Graph view JS/XML lives in the lazy bundle — patches must be there too.
        'web.assets_backend_lazy': [
            'ork_web_graph_multi_measure/static/src/graph_model_patch.js',
            'ork_web_graph_multi_measure/static/src/graph_renderer_patch.js',
            'ork_web_graph_multi_measure/static/src/graph_controller_patch.js',
            'ork_web_graph_multi_measure/static/src/graph_controller_patch.xml',
        ],
    }
}
