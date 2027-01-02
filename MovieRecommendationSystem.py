import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class HybridMovieRecommender:
    def __init__(self, alpha: float = 0.5):
        """
        alpha: weight given to content-based similarity (0.0 to 1.0).
               (1 - alpha) is given to collaborative filtering similarity.
        """
        if not 0.0 <= alpha <= 1.0:
            raise ValueError("alpha must be between 0.0 and 1.0")
        self.alpha = alpha
        self.movies = None
        self.ratings = None
        self.content_sim = None
        self.collab_sim = None
        self.user_item_matrix = None
        self.user_means = None
        self.movie_id_to_idx = {}

    def fit(self, movies_df: pd.DataFrame, ratings_df: pd.DataFrame) -> "HybridMovieRecommender":
        self.movies = movies_df.reset_index(drop=True).copy()
        self.ratings = ratings_df.copy()
        self.movie_id_to_idx = {
            mid: idx for idx, mid in enumerate(self.movies["movie_id"])
        }

        # 1. Content-based similarity on genres (upweighted) + plot summary
        clean_genres = self.movies["genres"].fillna("").str.replace("|", " ", regex=False)
        clean_plots = self.movies["plot"].fillna("")
        corpus = (clean_genres + " " + clean_genres + " " + clean_plots).str.lower()

        tfidf = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,
            sublinear_tf=True,
        )
        tfidf_matrix = tfidf.fit_transform(corpus)
        self.content_sim = cosine_similarity(tfidf_matrix)

        # 2. Collaborative filtering (mean-centered item-item cosine similarity)
        pivot = self.ratings.pivot_table(
            index="user_id",
            columns="movie_id",
            values="rating",
        ).reindex(columns=self.movies["movie_id"])

        self.user_means = pivot.mean(axis=1)
        centered = pivot.sub(self.user_means, axis=0).fillna(0.0)
        self.user_item_matrix = pivot

        # Transpose so each row is a movie vector across all users
        item_matrix = centered.T.to_numpy()
        raw_item_sim = cosine_similarity(item_matrix)
        # Shift [-1, 1] similarity to [0, 1] so it matches TF-IDF cosine scale
        self.collab_sim = np.clip((raw_item_sim + 1.0) / 2.0, 0.0, 1.0)

        return self

    def recommend_similar(self, title: str, top_n: int = 5) -> pd.DataFrame:
        """Top-N movies similar to a seed title using hybrid similarity."""
        matches = self.movies.index[
            self.movies["title"].str.lower() == title.lower()
        ].tolist()
        if not matches:
            raise ValueError(f"Movie title not found: {title!r}")

        idx = matches[0]
        c_scores = self.content_sim[idx]
        cf_scores = self.collab_sim[idx]

        # Cold-start check: if movie has no ratings, rely on content similarity
        movie_id = self.movies.loc[idx, "movie_id"]
        has_ratings = self.user_item_matrix[movie_id].notna().any()
        blended = (
            self.alpha * c_scores + (1.0 - self.alpha) * cf_scores
            if has_ratings
            else c_scores
        )

        result = self.movies[["movie_id", "title", "genres"]].copy()
        result["content_score"] = np.round(c_scores, 4)
        result["collab_score"] = np.round(cf_scores, 4)
        result["hybrid_score"] = np.round(blended, 4)

        return (
            result.drop(index=idx)
            .sort_values("hybrid_score", ascending=False)
            .head(top_n)
            .reset_index(drop=True)
        )

    def recommend_for_user(
        self, user_id: int, top_n: int = 5, like_threshold: float = 3.5
    ) -> pd.DataFrame:
        """Personalized top-N unseen movies based on a user's watch history."""
        n_movies = len(self.movies)
        if user_id not in self.user_item_matrix.index:
            # Cold-start user: fall back to highest average-rated films
            stats = (
                self.ratings.groupby("movie_id")["rating"]
                .mean()
                .reindex(self.movies["movie_id"])
                .fillna(0.0)
                .to_numpy()
            )
            out = self.movies[["movie_id", "title", "genres"]].copy()
            out["score"] = np.round(stats, 4)
            return out.sort_values("score", ascending=False).head(top_n).reset_index(drop=True)

        user_row = self.user_item_matrix.loc[user_id]
        watched_ids = set(user_row.dropna().index)
        liked = user_row[user_row >= like_threshold]

        # If user rated nothing above threshold, use all rated items weighted positively
        if liked.empty:
            liked = user_row.dropna()

        blended_matrix = self.alpha * self.content_sim + (1.0 - self.alpha) * self.collab_sim
        scores = np.zeros(n_movies, dtype=float)
        weight_sum = 0.0

        for mid, rating in liked.items():
            m_idx = self.movie_id_to_idx[mid]
            weight = max(float(rating) - 2.5, 0.25)
            scores += weight * blended_matrix[m_idx]
            weight_sum += weight

        if weight_sum > 0:
            scores /= weight_sum

        out = self.movies[["movie_id", "title", "genres"]].copy()
        out["score"] = np.round(scores, 4)
        out = out[~out["movie_id"].isin(watched_ids)]

        return out.sort_values("score", ascending=False).head(top_n).reset_index(drop=True)


def precision_at_k(recommended_ids: list[int], relevant_ids: set[int], k: int) -> float:
    """Fraction of top-K recommended movies that the user actually liked."""
    top_k = recommended_ids[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for mid in top_k if mid in relevant_ids)
    return hits / len(top_k)


if __name__ == "__main__":
    movies_data = pd.DataFrame([
        (1, "Inception", "Sci-Fi|Thriller|Action", "A thief enters shared dreams to plant an idea inside a CEO subconscious."),
        (2, "Interstellar", "Sci-Fi|Drama|Adventure", "Astronauts travel through a wormhole in space to save humanity from famine."),
        (3, "Shutter Island", "Thriller|Mystery|Drama", "A federal marshal investigates a missing patient at a remote mental asylum."),
        (4, "The Prestige", "Mystery|Drama|Sci-Fi", "Two rival magicians obsess over a dangerous teleportation stage illusion."),
        (5, "The Matrix", "Sci-Fi|Action", "A hacker discovers reality is a simulated world controlled by machines."),
        (6, "Memento", "Mystery|Thriller", "A man with short-term memory loss uses notes and tattoos to track a killer."),
        (7, "The Martian", "Sci-Fi|Adventure|Drama", "A stranded astronaut uses science and botany to survive alone on Mars."),
        (8, "Superbad", "Comedy", "Two high school friends try to buy alcohol for a graduation party."),
        (9, "The Hangover", "Comedy", "Friends wake up in Las Vegas with memory loss and search for the groom."),
        (10, "Arrival", "Sci-Fi|Drama|Mystery", "A linguist works to decode alien language after spacecraft land on Earth."),
    ], columns=["movie_id", "title", "genres", "plot"])

    ratings_data = pd.DataFrame([
        (101, 1, 5.0), (101, 2, 4.5), (101, 4, 5.0), (101, 8, 1.5),
        (102, 1, 4.5), (102, 4, 4.5), (102, 6, 5.0), (102, 3, 4.0), (102, 9, 2.0),
        (103, 2, 5.0), (103, 7, 4.5), (103, 10, 5.0), (103, 8, 2.0),
        (104, 8, 5.0), (104, 9, 4.5), (104, 2, 2.0),
        (105, 1, 5.0), (105, 5, 4.5), (105, 6, 4.5), (105, 10, 4.0),
    ], columns=["user_id", "movie_id", "rating"])

    model = HybridMovieRecommender(alpha=0.5).fit(movies_data, ratings_data)

    print("Top-4 similar to 'Inception':")
    print(model.recommend_similar("Inception", top_n=4).to_string(index=False))

    print("\nTop-4 personalized for User 101:")
    recs = model.recommend_for_user(user_id=101, top_n=4)
    print(recs.to_string(index=False))
