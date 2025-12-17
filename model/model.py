from database.dao import DAO
import networkx as nx

# Mappatura difficoltà -> fattore
FATTORE_DIFFICOLTA = {
    'facile': 1.0,
    'media': 1.5,
    'difficile': 2.0
}

class Model:
    def __init__(self):
        """Definire le strutture dati utili"""
        self.rifugi = None  # Dizionario con tutti i nodi che rispettano `anno` <= year
        self.connessioni = None  # Dizionario con tutte le connessioni
        self.G = nx.Graph()

    def build_weighted_graph(self, year: int):
        """
        Costruisce il grafo pesato dei rifugi considerando solo le connessioni con campo `anno` <= year passato
        come argomento.
        Il peso del grafo è dato dal prodotto "distanza * fattore_difficolta"
        """
        # prendo i rifugi coinvolti fino all'anno specificato
        self.rifugi = DAO.get_all_rifugi(year)

        # prendo le connessioni fino all'anno specificato
        self.connessioni = DAO.get_connessioni(self.rifugi, year)

        # pulisco il grafo e lo ricreo
        self.G.clear()

        # aggiungo i nodi (oggetti Rifugio)
        self.G.add_nodes_from(self.rifugi.values())

        # Aggiungo gli archi pesati
        for c in self.connessioni.values():
            r1, r2 = c.r1, c.r2
            peso = self._calcola_peso(c)
            if peso is not None:
                self.G.add_edge(r1, r2, weight=peso)

    def _calcola_peso(self, connessione):
        """
        Calcola il peso di un arco: distanza * fattore difficoltà.
        Se i dati non sono validi, ritorna None.
        :param connessione: arco del grafo
        :return: peso dell'arco
        """
        try:
            distanza = float(getattr(connessione, 'distanza'))
        except Exception:
            return None  # segnala che l'arco non deve essere inserito

        difficolta = getattr(connessione, 'difficolta', None)
        if difficolta not in FATTORE_DIFFICOLTA:
            return None  # difficoltà non valida

        fattore = FATTORE_DIFFICOLTA[difficolta]
        return distanza * fattore

    def get_edges_weight_min_max(self):
        """
        Restituisce min e max peso degli archi nel grafo
        :return: il peso minimo degli archi nel grafo
        :return: il peso massimo degli archi nel grafo
        """
        pesi = [d['weight'] for _, _, d in self.G.edges(data=True)]
        if not pesi:
            return None, None
        return min(pesi), max(pesi)

    def count_edges_by_threshold(self, soglia):
        """
        Conta il numero di archi con peso < soglia e > soglia
        :param soglia: soglia da considerare nel conteggio degli archi
        :return minori: archi con peso < soglia
        :return maggiori: archi con peso > soglia
        """
        minori = sum(1 for _, _, d in self.G.edges(data=True) if d['weight'] < soglia)
        maggiori = sum(1 for _, _, d in self.G.edges(data=True) if d['weight'] > soglia)
        return minori, maggiori

    def shortest_path_dijkstra(self, soglia):
        """
        Restituisce la lista di nodi del cammino minimo (somma dei pesi minima) il cui percorso è fatto solo da archi
        con peso >soglia (usa funzioni di NetworkX (Dijkstra)). Se non esiste alcun percorso valido restituisce [].
        :param soglia: il cammino minimo individuato deve essere fatto da archi il cui peso deve essere >soglia
        :return: il cammino minimo come lista di archi [(u,v,attr), ...] oppure []
        """
        # sottografo con soli archi validi
        edges_ok = [(u, v) for u, v, attr in self.G.edges(data=True) if attr.get('weight', 0.0) > soglia]
        if not edges_ok:
            return []

        H = self.G.edge_subgraph(edges_ok).copy()
        nodes = list(H.nodes)
        if len(nodes) < 2:
            return []

        best_cost = float('inf')
        best_edges = []

        for src in nodes:
            lengths, paths = nx.single_source_dijkstra(H, src, weight='weight')
            for dst, cost in lengths.items():
                if src.id >= dst.id or cost >= best_cost:
                    continue
                path_nodes = paths.get(dst)
                if not path_nodes or len(path_nodes) < 3:
                    continue
                # converti nodi -> archi con attributi
                edges_list = []
                for u, v in zip(path_nodes, path_nodes[1:]):
                    attr = H.get_edge_data(u, v) or self.G.get_edge_data(u, v)
                    edges_list.append((u, v, attr))
                best_cost = cost
                best_edges = edges_list

        return best_edges

    def shortest_path_recursive(self, soglia):
        """
        Restituisce la lista di nodi del cammino minimo (somma dei pesi minima) il cui percorso è fatto solo da archi
        con peso >soglia (usa la ricorsione). Se non esiste alcun percorso valido restituisce [].
        :param soglia: il cammino minimo individuato deve essere fatto da archi il cui peso deve essere >soglia
        :return: il cammino minimo come lista di archi [(u,v,attr), ...] oppure []
        """
        # stato per la ricerca
        self.sol_best_edges = []  # lista di archi (u,v,attr) della migliore soluzione trovata
        self.best_cost = float('inf')  # costo minimo trovato

        # avvia ricerca da ogni nodo
        for n in self._get_nodes():
            partial = [n]
            partial_edges = []
            self._ricorsione(partial, partial_edges, soglia)

        return self.sol_best_edges

    def _ricorsione(self, partial_nodes, partial_edges, soglia):
        """
        Ricorsione che esplora percorsi semplici composti da archi con peso > soglia.
        :param partial_nodes: lista di nodi già considerati nel cammino
        :param partial_edges: lista di archi già considerati nel cammino
        :param soglia: la soglia oltre la quale deve essere il peso di ogni arco
        """
        n_last = partial_nodes[-1]  # Prende l'ultimo nodo inserito
        neighs = self._get_admissible_neighbs(n_last, partial_nodes, soglia)

        # caso terminale: nessun vicino ammissibile
        if not neighs:
            if partial_edges:
                cost = self._compute_weight_path(partial_edges)
                if cost < self.best_cost and len(partial_edges) >= 2:
                    self.best_cost = cost
                    self.sol_best_edges = partial_edges[:]
            return

        # esplora ogni vicino ammesso
        for v in neighs:
            edge_attr = self.G.get_edge_data(n_last, v)
            partial_nodes.append(v)
            partial_edges.append((n_last, v, edge_attr))
            self._ricorsione(partial_nodes, partial_edges, soglia)
            partial_nodes.pop()
            partial_edges.pop()

    def _get_admissible_neighbs(self, node, partial_nodes, soglia):
        """
        Restituisce i vicini ammissibili:
          - non ancora visitati (evita cicli)
          - l'arco (node, v) esiste e ha 'weight' > soglia
        :param node: il nodo da considerare
        :param partial_nodes: lista di nodi già considerati nel cammino
        :param soglia: la soglia oltre la quale deve essere il peso di ogni arco
        :return: lista di vicini ammissibili
        """
        neighs = []
        for v in self.G.neighbors(node):
            if v in partial_nodes:
                continue
            attr = self.G.get_edge_data(node, v)
            if not attr:
                continue
            w = attr.get('weight', None)
            if w is None:
                continue
            # ora consideriamo solo archi con peso maggiore di soglia
            if w > soglia:
                neighs.append(v)
        return neighs

    def _compute_weight_path(self, edges):
        """
        Somma i pesi della lista 'edges' (elementi: (u,v,attr)).
        :param edges: lista di archi
        :return: la somma dei pesi di ogni arco
        """
        total = 0.0
        for _, _, attr in edges:
            if attr:
                total += float(attr.get('weight', 0.0))
        return total

    def _get_nodes(self):
        return self.G.nodes()
